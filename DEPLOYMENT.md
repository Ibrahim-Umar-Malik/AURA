# AURA + AURA Wear: live deployment

| Part | Where | Address |
|---|---|---|
| Store (AURA Wear) | Vercel project `aura` (root `aura/store`) | https://aura-five-lilac.vercel.app |
| Admin dashboard | Vercel project `aura-admin` (root `aura/frontend`) | https://aura-admin-cyan.vercel.app |
| Database | Neon project `aura-wear` (AWS us-east-1) | connection string in `deploy/.env.neon` (private) |
| AURA backend | this PC, behind a Cloudflare quick tunnel | published automatically (see below) |
| LLM (optional) | Kaggle, Qwen2.5-14B | `python aura.py start` / `kaggle-qwen-serving/push.py` |

Both Vercel projects deploy automatically on every push to `main` of
https://github.com/Ibrahim-Umar-Malik/AURA.

## Going live (each session)

```
python scripts/run_public_backend.py
```

This starts the backend against Neon, opens a Cloudflare tunnel and writes its address into the
database; the store chat and the dashboard read it on every visit, so nothing needs redeploying.
Keep the window open. **Ctrl+C** stops it and the sites show "AURA is offline".

For full AI replies also start the LLM (`python kaggle-qwen-serving/push.py start`, ~10 min, uses Kaggle
GPU quota, max 12 h per session); without it AURA still answers from the knowledge base and store data.

## Admin sign-in

User `admin`; the password is `ADMIN_PASSWORD` in `deploy/.env.space` (private file on this PC).
Add team members under Settings → Team members.

## Secrets (all private, gitignored, on this PC)

- `deploy/.env.space`: backend settings (Neon URL, SECRET_KEY, AURA_LINK_SECRET, ADMIN_PASSWORD, LLM, voice, STORE_URL, CORS)
- `deploy/.env.vercel-store`, `deploy/.env.vercel-admin`: values set on the Vercel projects
- `deploy/.env.neon`: Neon connection string
- root `.env`: Kaggle, ngrok, Hugging Face tokens

`AURA_LINK_SECRET` must be identical on the backend and the store (Vercel env var).

## Real-user analytics

The production database started with the catalogue only (no demo history), so every order, cart,
chat and return on the dashboard comes from real visitors. Share the store link; visitors see the
privacy notice in the footer and in the chat.

## Alternative: always-on hosting

`aura/backend/Dockerfile` runs the backend on any container host with 3 GB+ RAM (Hugging Face Spaces
now need PRO; Railway, Fly.io or a VM also work). Set the same variables as `deploy/.env.space`
plus `STORE_URL`/`CORS_ORIGINS`; `scripts/deploy_backend_to_hf.py` automates the Hugging Face route.
