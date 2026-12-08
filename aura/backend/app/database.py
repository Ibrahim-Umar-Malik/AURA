import asyncio
import logging

from sqlalchemy import String, cast, inspect, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from app.config import settings

IS_SQLITE = settings.DATABASE_URL.startswith("sqlite")


def _engine_kwargs() -> dict:
    if IS_SQLITE:
        return {"connect_args": {"check_same_thread": False}}
    # The database can be far away (Neon in the US, ~0.5 s per round trip from Pakistan), so every
    # round trip counts: no pre-ping query on checkout, and a pool large enough for parallel reads.
    # Opening a connection costs several seconds, so they are kept for 30 minutes; keep_alive() stops
    # Neon suspending meanwhile, and read_rows() retries once if a connection died anyway.
    kwargs: dict = {"pool_size": 12, "max_overflow": 8, "pool_recycle": 1800}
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


logger = logging.getLogger(__name__)


async def read_rows(stmt, *, bind=None, **params) -> list[dict]:
    """Run one read query in autocommit mode: a single round trip (no BEGIN/ROLLBACK).

    `stmt` is SQL text or a SQLAlchemy select; `bind` picks another engine (default: the app's).
    Retries once if a pooled connection went stale."""
    if isinstance(stmt, str):
        stmt = text(stmt)
    for attempt in (1, 2):
        try:
            async with (bind or engine).connect() as conn:
                conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
                result = await conn.execute(stmt, params)
                return [dict(r._mapping) for r in result]
        except Exception as e:  # dropped connection: the pool discards it, try once more
            if attempt == 2 or not getattr(e, "connection_invalidated", False):
                raise
    return []


def enum_text(column):
    """An enum column read as its stored name (e.g. 'ACTIVE'). Comparing/reading enums as text avoids
    asyncpg looking up the Postgres enum types, which costs extra round trips on pooled connections."""
    return cast(column, String)


async def warm_pool(connections: int = 10):
    """Open a few connections up front so the first dashboard load doesn't pay for TLS handshakes."""
    if IS_SQLITE:
        return
    try:
        await asyncio.gather(*(read_rows("select 1") for _ in range(connections)))
    except Exception as e:
        logger.warning("Database warm-up failed: %s", e)


async def keep_alive(interval: float = 120):
    """Touch the database regularly so Neon's compute doesn't suspend while AURA is online."""
    while True:
        await asyncio.sleep(interval)
        try:
            await read_rows("select 1")
        except Exception as e:
            logger.debug("keep-alive failed: %s", e)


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
