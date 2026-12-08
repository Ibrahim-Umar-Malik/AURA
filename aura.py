"""
AURA stack control: one command for everything.

    python aura.py start      Kaggle LLM (Qwen on 2x T4) + RAG index (ChromaDB) + backend + frontend
    python aura.py stop       stop frontend + backend, shut down the Kaggle LLM (frees GPU quota)
    python aura.py status     what's up and what's down
    python aura.py restart    stop then start

Options:
    --no-llm       start/stop: leave the Kaggle LLM alone (backend falls back to templates if it's down)
    --no-browser   start: don't open the chat page
    --hours N      start: cap the Kaggle session at N hours (Kaggle's own limit is 12)

Logs go to logs/backend.log and logs/frontend.log.
ChromaDB is embedded in the backend (no separate server); the RAG index is synced on start.
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(ROOT, "aura", "backend")
FRONTEND = os.path.join(ROOT, "aura", "frontend")
KAGGLE_DIR = os.path.join(ROOT, "kaggle-qwen-serving")
LOGS = os.path.join(ROOT, "logs")
PID_FILE = os.path.join(ROOT, ".aura_pids.json")
BACKEND_PORT, FRONTEND_PORT = 8001, 3000
CHAT_URL = f"http://localhost:{FRONTEND_PORT}/user/login"
IS_WINDOWS = os.name == "nt"

sys.path.insert(0, KAGGLE_DIR)
import push as kaggle_llm  # noqa: E402  (kaggle-qwen-serving/push.py)


def say(msg):
    print(f"[aura {time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------------------------------------------------------------- helpers
def port_open(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def http_ok(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except urllib.error.HTTPError as e:
        return e.code < 500
    except Exception:
        return False


def wait_for(check, what, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if check():
            return True
        time.sleep(2)
    say(f"{what} did not come up within {timeout}s; check the logs folder.")
    return False


def load_pids():
    try:
        with open(PID_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_pids(pids):
    with open(PID_FILE, "w") as f:
        json.dump(pids, f)


def spawn(name, cmd, cwd, env_extra=None):
    os.makedirs(LOGS, exist_ok=True)
    log = open(os.path.join(LOGS, f"{name}.log"), "w", encoding="utf-8")
    env = dict(os.environ, **(env_extra or {}))
    flags = 0
    if IS_WINDOWS:  # survive this console closing; no extra window
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, env=env,
                            creationflags=flags, start_new_session=not IS_WINDOWS)
    return proc.pid


def kill_tree(pid):
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(os.getpgid(pid), 15)
        except Exception:
            pass


def pids_on_port(port):
    if not IS_WINDOWS:
        out = subprocess.run(["lsof", "-ti", f"tcp:{port}"], capture_output=True, text=True).stdout
        return {int(p) for p in out.split()}
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    pids = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
            pids.add(int(parts[4]))
    return pids


# ---------------------------------------------------------------- components
def start_llm(hours):
    code = kaggle_llm.start(hours)
    if code != 0:
        say("LLM did not come up; AURA will answer with template replies until it does.")
    return code == 0


def sync_rag():
    say("RAG: syncing knowledge base into ChromaDB...")
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "app.scripts.build_kb"], cwd=BACKEND,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    summary = next((l for l in r.stdout.splitlines() if l.startswith("sync:")), None)
    if r.returncode != 0 or not summary:
        say("RAG sync failed:\n" + (r.stderr or r.stdout)[-1500:])
        return False
    say("RAG: " + summary)
    return True


def start_backend(pids):
    if port_open(BACKEND_PORT):
        say(f"Backend already running on :{BACKEND_PORT}")
        return True
    say(f"Backend: starting on :{BACKEND_PORT} (preloading AI models)...")
    pids["backend"] = spawn(
        "backend",
        [sys.executable, "-X", "utf8", "-m", "uvicorn", "app.main:app",
         "--host", "127.0.0.1", "--port", str(BACKEND_PORT)],
        BACKEND, {"AURA_PRELOAD_PIPELINE": "1"},
    )
    return wait_for(lambda: http_ok(f"http://127.0.0.1:{BACKEND_PORT}/api/health"), "Backend", 120)


def start_frontend(pids):
    if port_open(FRONTEND_PORT):
        say(f"Frontend already running on :{FRONTEND_PORT}")
        return True
    if not os.path.isdir(os.path.join(FRONTEND, "node_modules")):
        say("Frontend: installing npm packages (first run)...")
        subprocess.run(["npm.cmd" if IS_WINDOWS else "npm", "install", "--no-audit"], cwd=FRONTEND)
    say(f"Frontend: starting on :{FRONTEND_PORT}...")
    pids["frontend"] = spawn("frontend", ["npm.cmd" if IS_WINDOWS else "npm", "run", "dev"], FRONTEND)
    return wait_for(lambda: http_ok(f"http://127.0.0.1:{FRONTEND_PORT}/user/login", timeout=60),
                    "Frontend", 180)


# ---------------------------------------------------------------- commands
def start(use_llm=True, open_browser=True, hours=None):
    # The Kaggle server takes several minutes to boot, so it starts first, in parallel.
    llm_result = {}
    llm_thread = None
    if use_llm:
        say("LLM: checking the Kaggle server...")
        llm_thread = threading.Thread(target=lambda: llm_result.setdefault("ok", start_llm(hours)))
        llm_thread.start()

    pids = load_pids()
    rag_ok = sync_rag()
    backend_ok = start_backend(pids)
    save_pids(pids)
    frontend_ok = start_frontend(pids)
    save_pids(pids)

    if llm_thread:
        if llm_thread.is_alive():
            say("Waiting for the Kaggle LLM to finish booting (first boot ~10 min)...")
        llm_thread.join()

    print()
    status()
    if frontend_ok and open_browser:
        webbrowser.open(CHAT_URL)
    return 0 if (rag_ok and backend_ok and frontend_ok and llm_result.get("ok", not use_llm)) else 1


def stop(use_llm=True):
    pids = load_pids()
    for name, port in (("frontend", FRONTEND_PORT), ("backend", BACKEND_PORT)):
        targets = set(pids_on_port(port))
        if name in pids:
            targets.add(pids[name])
        if targets:
            for pid in targets:
                kill_tree(pid)
            say(f"{name.capitalize()} stopped.")
        else:
            say(f"{name.capitalize()} was not running.")
    if os.path.exists(PID_FILE):
        os.remove(PID_FILE)
    if use_llm:
        say("LLM: shutting down the Kaggle server...")
        kaggle_llm.stop()
    return 0


def status():
    llm = kaggle_llm.healthy()
    rows = [
        ("LLM (Kaggle, Qwen2.5-14B)", llm, kaggle_llm.base_url() + "/v1"),
        ("Backend (FastAPI + RAG)", http_ok(f"http://127.0.0.1:{BACKEND_PORT}/api/health"),
         f"http://localhost:{BACKEND_PORT}/docs"),
        ("Frontend (Next.js)", port_open(FRONTEND_PORT), CHAT_URL),
    ]
    for name, up, url in rows:
        print(f"  {'UP  ' if up else 'DOWN'}  {name:<28} {url}")
    print(f"        {'ChromaDB (embedded)':<28} {os.path.join(BACKEND, 'chroma_data')}")
    return 0 if all(up for _, up, _ in rows) else 1


if __name__ == "__main__":
    args = sys.argv[1:]
    cmd = args[0] if args else "status"
    use_llm = "--no-llm" not in args
    hours = args[args.index("--hours") + 1] if "--hours" in args else None
    if cmd == "start":
        sys.exit(start(use_llm, "--no-browser" not in args, hours))
    elif cmd == "stop":
        sys.exit(stop(use_llm))
    elif cmd == "restart":
        stop(use_llm)
        sys.exit(start(use_llm, "--no-browser" not in args, hours))
    elif cmd == "status":
        sys.exit(status())
    else:
        print(__doc__)
