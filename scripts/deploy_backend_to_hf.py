"""Deploy the AURA backend to a Hugging Face Space (Docker).

    python scripts/deploy_backend_to_hf.py --space YOUR_HF_USERNAME/aura-backend

What it does:
  1. creates the Space (public, Docker SDK) if it doesn't exist yet,
  2. uploads aura/backend (code, Dockerfile, knowledge base; no local DB, recordings or .env),
  3. copies every KEY=value line from deploy/.env.space into the Space's secrets.

Needs HF_TOKEN (a *write* token) in the project-root .env. The Space must be public so the store's
chat widget can reach it; no secrets are in the uploaded code (they live in the Space's secrets).
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "aura", "backend")
SPACE_ENV = os.path.join(ROOT, "deploy", ".env.space")


def read_env(path: str) -> dict:
    env = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    return env


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--space", required=True, help="e.g. ibrahimumalik/aura-backend")
    ap.add_argument("--skip-secrets", action="store_true")
    args = ap.parse_args()

    token = os.environ.get("HF_TOKEN") or read_env(os.path.join(ROOT, ".env")).get("HF_TOKEN")
    if not token:
        sys.exit("HF_TOKEN not found: add HF_TOKEN=hf_... (a write token) to the project-root .env")

    from huggingface_hub import HfApi
    api = HfApi(token=token)
    api.create_repo(args.space, repo_type="space", space_sdk="docker", private=False, exist_ok=True)
    print(f"Space ready: https://huggingface.co/spaces/{args.space}")

    api.upload_folder(
        repo_id=args.space, repo_type="space", folder_path=BACKEND,
        commit_message="Deploy AURA backend",
        ignore_patterns=[".env", "aura.db", "chroma_data/*", "voice_recordings/*", "tests/*", "evaluation/*",
                         "knowledge/*", "**/__pycache__/*", "*.pyc", ".pytest_cache/*", "aura_settings.json"],
    )
    print("Code uploaded; the Space is now building (first build ~10-15 min).")

    if not args.skip_secrets:
        secrets = read_env(SPACE_ENV)
        if not secrets:
            print(f"No secrets set: create {SPACE_ENV} (copy deploy/space.env.example) and run again.")
        for k, v in secrets.items():
            if v and not v.startswith("<"):
                api.add_space_secret(args.space, k, v)
                print(f"  secret set: {k}")
    sub = args.space.replace("/", "-").replace("_", "-").lower()
    print(f"\nWhen the build finishes:  https://{sub}.hf.space/api/health")


if __name__ == "__main__":
    main()
