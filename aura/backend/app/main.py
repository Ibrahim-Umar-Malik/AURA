import asyncio
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import create_all_tables, keep_alive, warm_pool, IS_SQLITE
from app.config import settings
from app.routers import auth, chat, conversations, analytics, knowledge, users, reports, voice, live, store_admin
from app.routers.settings_router import router as settings_router, apply_saved_settings
from app.auth.jwt_handler import hash_password


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_all_tables()
    await _seed_defaults()
    await apply_saved_settings()
    await warm_pool()
    pinger = None if IS_SQLITE else asyncio.create_task(keep_alive())
    # Background warm-up, one step at a time: two threads importing numpy/torch for the first time
    # at once can leave a module half-initialised ("partially initialized module 'numpy._typing'").
    warmup = asyncio.create_task(_warm_up(os.environ.get("AURA_PRELOAD_PIPELINE") == "1"))
    yield
    warmup.cancel()
    if pinger:
        pinger.cancel()


async def _warm_up(preload: bool):
    loop = asyncio.get_running_loop()
    if preload:
        # Load intent/sentiment models now instead of on the first chat message (~60 s).
        await loop.run_in_executor(None, chat._get_pipeline)
    # Index new/changed knowledge-base documents (first run downloads the embedding model).
    await _sync_knowledge_base()


async def _sync_knowledge_base():
    import logging
    try:
        from app.services.rag_service import sync_knowledge_base
        await sync_knowledge_base()
    except Exception as e:
        logging.getLogger(__name__).error(f"Knowledge base sync failed: {e}")


async def _seed_defaults():
    """Seed the default admin account on first run."""
    from app.database import AsyncSessionLocal
    from app.models.user import Admin, UserRole
    from sqlalchemy import select

    import logging
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Admin).where(Admin.username == "admin"))
        if not result.scalar_one_or_none():
            password = settings.ADMIN_PASSWORD or "admin123"
            if not settings.ADMIN_PASSWORD:
                logging.getLogger(__name__).warning(
                    "ADMIN_PASSWORD is not set: seeded 'admin' with the development password. Set it before deploying.")
            db.add(Admin(username="admin", passwordHash=hash_password(password), role=UserRole.ADMIN))
        await db.commit()


app = FastAPI(
    title=settings.APP_NAME,
    description="Automated Understanding and Realtime Analytics — Customer Service AI Platform",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(analytics.router)
app.include_router(knowledge.router)
app.include_router(users.router)
app.include_router(reports.router)
app.include_router(settings_router)
app.include_router(voice.router)
app.include_router(live.router)
app.include_router(store_admin.router)


@app.get("/api/health")
async def health():
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION}


@app.get("/")
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME} v{settings.APP_VERSION}",
        "docs": "/docs",
        "health": "/api/health",
    }
