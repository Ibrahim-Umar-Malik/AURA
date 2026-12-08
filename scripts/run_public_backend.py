"""Run the AURA backend on this PC and make it reachable from the deployed store and dashboard.

    python scripts/run_public_backend.py          (Ctrl+C to stop)

1. starts the backend (production settings from deploy/.env.space, Neon database) on port 8001,
2. opens a free Cloudflare quick tunnel to it (a new https://*.trycloudflare.com address each run),
3. writes that address into the Neon database (table app_setting, key "public_backend_url"),
   where the Vercel store and dashboard read it on every visit, so they never need a redeploy.
On exit the address is cleared, and the sites show AURA as offline.
"""
import asyncio
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "aura", "backend")
PORT = 8001
CLOUDFLARED = next((p for p in (r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
                                r"C:\Program Files\cloudflared\cloudflared.exe", "cloudflared")
                    if p == "cloudflared" or os.path.exists(p)), "cloudflared")


def read_env(path: str) -> dict:
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def say(msg: str):
    print(f"[aura-public {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def plain_dsn(url: str) -> str:
    """asyncpg DSN from the Neon URL (drop channel_binding, which asyncpg doesn't accept)."""
    return re.sub(r"[&?]channel_binding=[^&]*", "", url).replace("postgresql+asyncpg://", "postgresql://")


async def publish(dsn: str, value: dict | None, attempts: int = 6):
    """Write the address to the database, retrying through network blips (Neon may also be waking up)."""
    import asyncpg
    for i in range(attempts):
        try:
            conn = await asyncpg.connect(dsn, timeout=20)
            break
        except Exception as e:
            if i == attempts - 1:
                raise
            say(f"database not reachable yet ({type(e).__name__}); retrying...")
            await asyncio.sleep(5)
    try:
        await conn.execute('create table if not exists app_setting ("key" varchar(60) primary key, "value" text not null)')
        await conn.execute(
            'insert into app_setting ("key", "value") values ($1, $2) on conflict ("key") do update set "value" = excluded."value"',
            "public_backend_url", json.dumps(value or {}))
    finally:
        await conn.close()


def healthy(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "/api/health", timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    space = read_env(os.path.join(ROOT, "deploy", ".env.space"))
    env = dict(os.environ)
    env.update(space)
    env.update({
        "VOICE_STORE": "db",                  # recordings in Neon, like a cloud host
        "AURA_PRELOAD_PIPELINE": "1",
        "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
        "DEBUG": "false",
        "FORWARDED_ALLOW_IPS": "*",           # trust the tunnel's X-Forwarded-* headers (env: Windows CLI expands '*')
        "CORS_ORIGINS": space.get("CORS_ORIGINS", "") + ",http://localhost:3000,http://localhost:3002",
        "CORS_ORIGIN_REGEX": space.get("CORS_ORIGIN_REGEX", r"https://.*\.vercel\.app"),
    })
    dsn = plain_dsn(space["DATABASE_URL"])

    say(f"starting the AURA backend on port {PORT} (Neon database)...")
    backend = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                                "--port", str(PORT), "--proxy-headers"], cwd=BACKEND, env=env)
    _children.append(backend)
    for _ in range(120):
        if healthy(f"http://127.0.0.1:{PORT}"):
            break
        if backend.poll() is not None:
            sys.exit("backend exited during startup; see the output above")
        time.sleep(2)
    say("backend is up; opening the Cloudflare tunnel...")

    tunnel = subprocess.Popen([CLOUDFLARED, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    _children.append(tunnel)
    public = None
    for line in tunnel.stdout:
        m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
        if m:
            public = m.group(0)
            break
    # keep reading cloudflared's output, otherwise its pipe fills up and the tunnel stalls
    threading.Thread(target=lambda: [None for _ in tunnel.stdout], daemon=True).start()
    if not public:
        backend.terminate()
        sys.exit("cloudflared did not report a tunnel address")
    for _ in range(30):                       # DNS for a fresh tunnel takes a few seconds
        if healthy(public):
            break
        time.sleep(2)
    value = {"http": public, "ws": public.replace("https://", "wss://"), "since": time.strftime("%Y-%m-%dT%H:%M:%S")}
    asyncio.run(publish(dsn, value))
    say(f"AURA is public at {public}")
    say("the store and dashboard pick this address up automatically. Keep this window open; Ctrl+C to stop.")

    def stop(*_):
        say("stopping: clearing the public address, closing the tunnel and backend...")
        try:
            asyncio.run(publish(dsn, None))
        except Exception as e:
            say(f"could not clear the address: {e}")
        for p in (tunnel, backend):
            p.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while True:                                # keep draining cloudflared output; exit if a process dies
        if backend.poll() is not None or tunnel.poll() is not None:
            say("backend or tunnel stopped unexpectedly")
            stop()
        time.sleep(5)


_children: list[subprocess.Popen] = []


def _cleanup():
    for p in _children:
        if p.poll() is None:
            p.kill()


if __name__ == "__main__":
    import atexit
    atexit.register(_cleanup)     # never leave a backend or tunnel running if this script dies
    main()
