"""Run the AURA backend locally against the local Postgres (development only).

Start the database first:  npm --prefix aura/store run db:local
Production settings come from the hosting platform's environment variables, not from here.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "aura", "backend")


def store_env() -> dict:
    env = {}
    with open(os.path.join(ROOT, "aura", "store", ".env.local"), encoding="utf-8") as f:
        for line in f:
            if "=" in line and not line.startswith("#"):
                k, v = line.strip().split("=", 1)
                env[k] = v
    return env


env = dict(os.environ)
env.update({
    "DATABASE_URL": "postgresql+asyncpg://aura:aura-local@localhost:5433/aurawear",
    "AURA_LINK_SECRET": store_env()["AURA_LINK_SECRET"],
    "STORE_URL": "http://localhost:3002",
    "CORS_ORIGINS": "http://localhost:3000,http://localhost:3002",
    "DEBUG": "false",
    "AURA_PRELOAD_PIPELINE": "1",
    # Models are already in the local Hugging Face cache; don't depend on huggingface.co to start.
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
})
sys.exit(subprocess.call([sys.executable, "-X", "utf8", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                          "--port", "8001"], cwd=BACKEND, env=env))
