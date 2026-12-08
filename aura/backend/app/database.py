from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from app.config import settings

IS_SQLITE = settings.DATABASE_URL.startswith("sqlite")


def _engine_kwargs() -> dict:
    if IS_SQLITE:
        return {"connect_args": {"check_same_thread": False}}
    kwargs: dict = {"pool_pre_ping": True, "pool_recycle": 300}
    # Neon's pooled endpoint (pgbouncer) can't keep prepared statements between transactions.
    if "-pooler" in settings.DATABASE_URL:
        kwargs["connect_args"] = {"statement_cache_size": 0, "prepared_statement_cache_size": 0}
    return kwargs


engine = create_async_engine(settings.DATABASE_URL, echo=settings.DEBUG and IS_SQLITE, **_engine_kwargs())

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# Columns added after the first release. create_all() never alters existing tables, so these are
# added in place on startup (idempotent; ADD COLUMN keeps existing rows).
_ADDED_COLUMNS = [
    ("message", "audioPath", "VARCHAR(500)"),
    ("conversation", "alertLevel", "VARCHAR(20)"),
    ("conversation", "alertReason", "VARCHAR(300)"),
    ("conversation", "alertAt", "TIMESTAMP"),
    ("conversation", "handledBy", "VARCHAR(100)"),
    ("conversation", "source", "VARCHAR(20)"),
    ("conversation", "isDemo", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("conversation", "storeActions", "VARCHAR(300)"),
    ("customer", "storeCustomerId", "VARCHAR(36)"),
    ("knowledge_base", "content", "TEXT"),
]


async def create_all_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for table, column, ddl in _ADDED_COLUMNS:
            existing = await conn.run_sync(lambda c, t=table: {col["name"] for col in inspect(c).get_columns(t)})
            if column not in existing:
                await conn.exec_driver_sql(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {ddl}')


def store_enabled() -> bool:
    """The AURA Wear store tables exist only in the shared Postgres database."""
    return not IS_SQLITE
