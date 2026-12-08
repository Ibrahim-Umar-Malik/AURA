# Deploying AURA + AURA Wear

| Part | Host | Folder |
|---|---|---|
| Store (AURA Wear) | Vercel project 1 | `aura/store` |
| Admin dashboard | Vercel project 2 | `aura/frontend` |
| AURA backend | Hugging Face Space (Docker, free CPU) | `aura/backend` |
| Database | Neon Postgres (free) | store schema + AURA tables |
| LLM (optional) | Kaggle (`python aura.py start`) | `kaggle-qwen-serving` |

## 1. Neon database
1. Sign up at https://neon.tech, create a project (region: Singapore is closest to Pakistan).
2. Copy the **pooled** connection string (Dashboard → Connect → "Pooled connection").
3. Create the store tables and catalogue from your PC:
   ```
   cd aura/store
   set DATABASE_URL=<neon string>
   npm run db:migrate
   npm run db:seed            (catalogue only — recommended for real analytics)
   npm run db:seed -- --demo  (optional: flagged demo history for a fuller dashboard)
   ```

## 2. Secrets
Generate three random strings: `python -c "import secrets;print(secrets.token_urlsafe(32))"`
for `SECRET_KEY`, `STORE_SESSION_SECRET` and `AURA_LINK_SECRET` (the last must be identical on the
store and the backend). Choose a strong `ADMIN_PASSWORD`.

## 3. Hugging Face Space (backend)
1. Account at https://huggingface.co → Settings → Access Tokens → **Create new token → Write**.
2. Add `HF_TOKEN=hf_...` to the project-root `.env` (never commit it).
3. Copy `deploy/space.env.example` to `deploy/.env.space` and fill it in.
4. Run `python scripts/deploy_backend_to_hf.py --space YOUR_USERNAME/aura-backend`.
5. Wait for the build (10–15 min), then open `https://YOUR_USERNAME-aura-backend.hf.space/api/health`.

## 4. GitHub + Vercel (store and admin)
1. Create a GitHub repo and push this folder (`.gitignore` keeps secrets, databases and zips out).
2. On https://vercel.com: **Add New → Project** → import the repo → Root Directory `aura/store`,
   environment variables from `deploy/store.env.example` → Deploy.
3. Again for the admin: Root Directory `aura/frontend`, variables from `deploy/admin.env.example`.
4. Put both Vercel URLs into the Space secrets `STORE_URL` and `CORS_ORIGINS`, then restart the Space.

## 5. Check
Store loads → register → order → "Ask AURA: where is my order?" shows it → admin dashboard login
→ Store → Orders → mark Dispatched → ask AURA again (tracking shown).

## Operating notes
- The Kaggle LLM runs at most 12 h per session (~30 GPU h/week). When it is off, AURA still answers
  from the knowledge base and store data ("basic answer").
- A free Space sleeps after 48 h without visitors; open the health URL to wake it.
- Use **Real users only** on the dashboard to exclude seeded demo data.
