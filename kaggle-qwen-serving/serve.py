"""
Qwen 2.5 OpenAI-compatible inference server for a Kaggle GPU batch kernel.

Runs unattended on Kaggle (2x T4): installs vLLM, serves the model on :8000,
exposes it on the fixed ngrok domain the AURA backend points at, and keeps the
job alive with a health-check loop until Kaggle's session limit or the kill switch.

Secrets are injected by push.py at push time (placeholders below); environment
variables with the same names override them.
"""
import hashlib
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.request

# ---------------------------------------------------------------- config
INJECTED = {
    "NGROK_AUTHTOKEN": "__NGROK_AUTHTOKEN__",
    "NGROK_DOMAIN": "__NGROK_DOMAIN__",
    "VLLM_API_KEY": "__VLLM_API_KEY__",
}


def setting(name, default=""):
    """Env var > value injected by push.py > default."""
    if os.environ.get(name):
        return os.environ[name]
    value = INJECTED.get(name, "")
    if value and not (value.startswith("__") and value.endswith("__")):
        return value
    return default


MODEL = setting("MODEL_ID", "Qwen/Qwen2.5-14B-Instruct-AWQ")
SERVED_NAME = setting("SERVED_MODEL_NAME", "qwen2.5-14b-instruct")
MAX_MODEL_LEN = setting("MAX_MODEL_LEN", "8192")
VLLM_VERSION = setting("VLLM_VERSION", "0.9.2")  # last line with V0 engine; Turing (T4) friendly
PORT = 8000
WORKDIR = "/kaggle/working"
VLLM_LOG = os.path.join(WORKDIR, "vllm.log")

NGROK_AUTHTOKEN = setting("NGROK_AUTHTOKEN")
NGROK_DOMAIN = setting("NGROK_DOMAIN")
API_KEY = setting("VLLM_API_KEY") or secrets.token_urlsafe(24)


# Kill switch: a GET to this secret path (derived from the API key, so only the key holder can
# compute it) shows up in vLLM's access log; the keep-alive loop then shuts everything down.
# Kaggle's API can't cancel a running batch session, so this is how push.py stops the server.
SHUTDOWN_PATH = "/__shutdown__/" + hashlib.sha256(f"aura-shutdown:{API_KEY}".encode()).hexdigest()[:32]
SHUTDOWN = threading.Event()


def log(msg):
    print(f"[serve {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd):
    log("$ " + " ".join(cmd))
    subprocess.run(cmd, check=True)


# ---------------------------------------------------------------- install
VENV = "/tmp/vllm-venv"  # outside /kaggle/working so it isn't saved as kernel output
VLLM_PY = f"{VENV}/bin/python"


def install():
    # Kaggle's image is Python 3.13; vLLM 0.9.x only ships wheels up to 3.12, so run it in a uv venv.
    run([sys.executable, "-m", "pip", "install", "-q", "uv", "pyngrok"])
    run([sys.executable, "-m", "uv", "venv", VENV, "--python", "3.12", "--seed"])
    run([sys.executable, "-m", "uv", "pip", "install", "--python", VLLM_PY, f"vllm=={VLLM_VERSION}",
         "transformers==4.53.3"])  # >=4.54 registers 'aimv2' itself and breaks vLLM 0.9.x imports


# ---------------------------------------------------------------- server
def gpu_count():
    try:
        out = subprocess.check_output(["nvidia-smi", "-L"], text=True)
        return max(1, len(out.strip().splitlines()))
    except Exception:
        return 1


def start_vllm():
    tp = gpu_count()
    quant = ["--quantization", "awq"] if "awq" in MODEL.lower() else []
    cmd = [
        VLLM_PY, "-m", "vllm.entrypoints.openai.api_server",
        "--model", MODEL,
        "--served-model-name", SERVED_NAME,
        "--host", "0.0.0.0", "--port", str(PORT),
        "--dtype", "half",                      # T4 has no bf16
        "--max-model-len", MAX_MODEL_LEN,
        "--gpu-memory-utilization", "0.90",
        "--tensor-parallel-size", str(tp),
        "--disable-custom-all-reduce",          # T4s on Kaggle have no P2P/NVLink
        "--enforce-eager",                      # skip CUDA graph capture; saves VRAM + startup time
        "--api-key", API_KEY,
        *quant,
    ]
    env = dict(os.environ, VLLM_USE_V1="0", VLLM_WORKER_MULTIPROC_METHOD="spawn")
    env.pop("PYTHONPATH", None)  # keep Kaggle's 3.13 site-packages out of the 3.12 venv
    log(f"starting vLLM on {tp} GPU(s): {MODEL}")
    logf = open(VLLM_LOG, "w")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)

    def pump():
        for line in proc.stdout:
            if SHUTDOWN_PATH in line:          # uvicorn access log: "GET /__shutdown__/... 404"
                log("shutdown requested via kill switch")
                SHUTDOWN.set()
                continue                       # keep the secret path out of the logs
            sys.stdout.write("[vllm] " + line)
            sys.stdout.flush()
            logf.write(line)
            logf.flush()

    threading.Thread(target=pump, daemon=True).start()
    return proc


def healthy():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def wait_for_server(proc, timeout=45 * 60):
    start = time.time()
    while time.time() - start < timeout:
        if proc.poll() is not None:
            raise RuntimeError(f"vLLM exited with code {proc.returncode}; see log above")
        if healthy():
            log(f"vLLM healthy after {int(time.time() - start)}s")
            return
        time.sleep(10)
    raise TimeoutError("vLLM did not become healthy in time")


# ---------------------------------------------------------------- tunnels
def start_tunnel() -> str:
    from pyngrok import conf, ngrok
    conf.get_default().auth_token = NGROK_AUTHTOKEN
    if not NGROK_DOMAIN:
        url = ngrok.connect(addr=str(PORT), proto="http").public_url
    else:
        # Newer ngrok agents dropped the "domain" field in favour of "url"; older ones only know "domain".
        try:
            url = ngrok.connect(addr=str(PORT), proto="http", url=f"https://{NGROK_DOMAIN}").public_url
        except Exception as e:
            log(f"ngrok 'url' option rejected ({e}); retrying with 'domain'")
            url = ngrok.connect(addr=str(PORT), proto="http", domain=NGROK_DOMAIN).public_url
    log(f"Qwen server live: {url}/v1  (model {SERVED_NAME})")
    return url


def stop_tunnel():
    from pyngrok import ngrok
    ngrok.kill()


def tunnel_ok(url):
    try:
        req = urllib.request.Request(url + "/health", headers={"ngrok-skip-browser-warning": "1"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


# ---------------------------------------------------------------- main
def main():
    try:
        log(subprocess.check_output(["nvidia-smi", "-L"], text=True).strip())
    except Exception:
        sys.exit("No GPU attached to this session (Accelerator: None). "
                 "Check phone verification / GPU quota on Kaggle, then repush.")
    install()
    proc = start_vllm()
    wait_for_server(proc)
    url = start_tunnel()

    tunnel_failures = 0
    while True:  # keep the Kaggle batch job alive until Kaggle's limit or the kill switch
        if SHUTDOWN.wait(60):
            log("stopping vLLM and tunnel; exiting so Kaggle releases the GPU")
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
            stop_tunnel()
            return
        if proc.poll() is not None:
            raise RuntimeError(f"vLLM died with code {proc.returncode}")
        if tunnel_ok(url):
            tunnel_failures = 0
            log(f"alive  {url}")
            continue
        tunnel_failures += 1
        log(f"tunnel check failed ({tunnel_failures})")
        if tunnel_failures >= 3:
            stop_tunnel()
            url = start_tunnel()
            tunnel_failures = 0


if __name__ == "__main__":
    main()
