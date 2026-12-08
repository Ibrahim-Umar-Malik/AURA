"""
Start / stop / monitor the Kaggle serving kernel.

    python push.py start [--hours 9]  push the server (2x T4) unless it's already up; wait until live
    python push.py stop               shut the server down (kill switch) and release the GPU
    python push.py health             is the public endpoint answering?
    python push.py push [--hours 9]   push a new version without waiting
    python push.py status             kernel run status
    python push.py logs               print the latest run's log (live while running)
    python push.py info               print the endpoint URL and API key

Secrets come from the project-root .env (never committed): KAGGLE_API_TOKEN,
NGROK_AUTHTOKEN, NGROK_DOMAIN, VLLM_API_KEY (generated on first push).
They are embedded into the private kernel's source at push time (user-approved).
"""
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(HERE, "..", ".env")
BUILD = os.path.join(HERE, "build")
OUTPUT = os.path.join(HERE, "output")
SECRET_KEYS = ["NGROK_AUTHTOKEN", "NGROK_DOMAIN", "VLLM_API_KEY"]
ACTIVE = ("RUNNING", "QUEUED")


def load_env():
    env = {}
    if os.path.exists(ENV_FILE):
        for line in open(ENV_FILE, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                env[k.strip()] = v.strip()
    return env


def save_env_value(key, value):
    with open(ENV_FILE, "a", encoding="utf-8") as f:
        f.write(f"{key}={value}\n")


def kernel_id():
    with open(os.path.join(HERE, "kernel-metadata.json")) as f:
        return json.load(f)["id"]


def kaggle(*args):
    env = dict(os.environ, PYTHONUTF8="1")  # kernel logs contain non-cp1252 characters
    env.update({k: v for k, v in load_env().items() if k.startswith("KAGGLE_")})
    return subprocess.run([sys.executable, "-m", "kaggle", *args], env=env).returncode


def kaggle_api():
    os.environ.update({k: v for k, v in load_env().items() if k.startswith("KAGGLE_")})
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    return api


def kernel_status() -> str:
    """'RUNNING', 'QUEUED', 'COMPLETE', 'ERROR', 'CANCEL_ACKNOWLEDGED', ... or 'UNKNOWN'."""
    try:
        return str(kaggle_api().kernels_status(kernel_id()).status).rsplit(".", 1)[-1]
    except Exception as e:
        print(f"  (status check failed: {e})")
        return "UNKNOWN"


def base_url():
    return f"https://{load_env()['NGROK_DOMAIN']}"


def _get(path, timeout=15):
    req = urllib.request.Request(base_url() + path, headers={"ngrok-skip-browser-warning": "1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


def healthy() -> bool:
    return _get("/health") == 200


def shutdown_path():
    key = load_env()["VLLM_API_KEY"]
    return "/__shutdown__/" + hashlib.sha256(f"aura-shutdown:{key}".encode()).hexdigest()[:32]


# ---------------------------------------------------------------- push
def push(hours=None):
    env = load_env()
    if not env.get("VLLM_API_KEY"):
        env["VLLM_API_KEY"] = "sk-" + secrets.token_urlsafe(24)
        save_env_value("VLLM_API_KEY", env["VLLM_API_KEY"])
    if not env.get("NGROK_AUTHTOKEN") or not env.get("NGROK_DOMAIN"):
        print("NGROK_AUTHTOKEN and NGROK_DOMAIN must be set in .env")
        return 1

    shutil.rmtree(BUILD, ignore_errors=True)
    os.makedirs(BUILD)
    src = open(os.path.join(HERE, "serve.py"), encoding="utf-8").read()
    for key in SECRET_KEYS:
        src = src.replace(f"__{key}__", env.get(key, ""))
    with open(os.path.join(BUILD, "serve.py"), "w", encoding="utf-8") as f:
        f.write(src)
    shutil.copy(os.path.join(HERE, "kernel-metadata.json"), BUILD)

    args = ["kernels", "push", "-p", BUILD, "--accelerator", "NvidiaTeslaT4"]
    if hours:
        args += ["-t", str(int(float(hours) * 3600))]
    code = kaggle(*args)
    shutil.rmtree(BUILD, ignore_errors=True)  # don't leave rendered secrets on disk
    return code


# ---------------------------------------------------------------- start / stop
def _relay_progress(stop_event):
    """Print the kernel's own '[serve ...]' progress lines from the live log stream."""
    try:
        api = kaggle_api()
        for event in api.kernels_logs_stream(kernel_id()):
            if stop_event.is_set():
                return
            data = (event.get("data") or "").rstrip()
            if data.startswith("[serve"):
                print("  kaggle:", data, flush=True)
    except Exception:
        pass  # progress is best-effort; health polling decides success


def start(hours=None, timeout_min=30) -> int:
    if healthy():
        print(f"LLM already live at {base_url()}")
        return 0
    status = kernel_status()
    if status in ACTIVE:
        print(f"Kernel already {status}; waiting for the endpoint...")
    else:
        print("Pushing the serving kernel to Kaggle (2x T4)...")
        if push(hours) != 0:
            return 1
        time.sleep(20)  # let the new version register before polling status

    stop_relay = threading.Event()
    threading.Thread(target=_relay_progress, args=(stop_relay,), daemon=True).start()
    deadline = time.time() + timeout_min * 60
    try:
        while time.time() < deadline:
            if healthy():
                print(f"LLM live at {base_url()}/v1  (model qwen2.5-14b-instruct)")
                return 0
            status = kernel_status()
            if status not in ACTIVE + ("UNKNOWN",):
                print(f"Kernel stopped with status {status}. Last log lines:")
                try:
                    print("\n".join(kaggle_api().kernels_logs(kernel_id()).splitlines()[-25:]))
                except Exception:
                    pass
                return 1
            time.sleep(20)
        print(f"Timed out after {timeout_min} min waiting for the endpoint (status {status}).")
        return 1
    finally:
        stop_relay.set()


def _down_for_good(checks=3, gap=10) -> bool:
    """The endpoint must fail several checks in a row: ngrok blips aren't a shutdown."""
    for _ in range(checks):
        if healthy():
            return False
        time.sleep(gap)
    return True


def stop(timeout=180) -> int:
    # Note: kernels_status reports only the *latest* version, and pushing a newer version does
    # NOT cancel an older run, so the endpoint itself is the source of truth here.
    if not healthy() and kernel_status() not in ACTIVE:
        print("LLM server is not running.")
        return 0
    print("Sending shutdown signal to the LLM server...")
    _get(shutdown_path())
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _down_for_good() and kernel_status() not in ACTIVE:
            print("LLM server stopped; Kaggle GPU released.")
            return 0
        time.sleep(10)
    print("The server didn't stop (runs started before the kill switch existed ignore it).\n"
          f"Stop it at https://www.kaggle.com/code/{kernel_id()} (open the running version > Cancel run),\n"
          "otherwise it ends at Kaggle's 12-hour limit.")
    return 1


def info():
    env = load_env()
    domain = env.get("NGROK_DOMAIN")
    print("endpoint:", f"https://{domain}/v1/chat/completions" if domain else "(unknown domain; see logs/webhook)")
    print("model:    qwen2.5-14b-instruct")
    print("api key: ", env.get("VLLM_API_KEY", "(not generated yet; run push first)"))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    hours = sys.argv[sys.argv.index("--hours") + 1] if "--hours" in sys.argv else None
    if cmd == "start":
        sys.exit(start(hours))
    elif cmd == "stop":
        sys.exit(stop())
    elif cmd == "health":
        ok = healthy()
        print("live" if ok else "down", base_url())
        sys.exit(0 if ok else 1)
    elif cmd == "push":
        sys.exit(push(hours))
    elif cmd == "status":
        sys.exit(kaggle("kernels", "status", kernel_id()))
    elif cmd == "logs":
        sys.exit(kaggle("kernels", "logs", kernel_id()))
    elif cmd == "info":
        info()
    else:
        print(__doc__)
