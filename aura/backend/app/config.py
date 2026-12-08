from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # App
    APP_NAME: str = "AURA"
    APP_VERSION: str = "2.0.0"
    DEBUG: bool = True

    # Database. Local default is SQLite; deployments use Postgres (Neon), e.g.
    # postgresql+asyncpg://user:pass@host/db?ssl=require. The AURA Wear store tables live in the
    # same Postgres database (schema "store"); store features switch off on SQLite.
    DATABASE_URL: str = "sqlite+aiosqlite:///./aura.db"

    # JWT (admin portal)
    SECRET_KEY: str = "aura-secret-key-change-in-production-2026"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    ADMIN_PASSWORD: str = ""     # password for the seeded "admin" account (set it in production)

    # Browser origins allowed to call the API (comma-separated), e.g. the Vercel admin + store URLs.
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://localhost:3002"
    CORS_ORIGIN_REGEX: str = ""   # e.g. https://.*\.vercel\.app to allow Vercel deployments and previews

    # AURA Wear store link: shared secret that signs the chat widget's customer token
    # (must equal AURA_LINK_SECRET in the store), and the store's public URL for links in chat.
    AURA_LINK_SECRET: str = ""
    STORE_URL: str = "http://localhost:3002"
    SUPPORT_EMAIL: str = "support@aurawear.example"   # shown when a human isn't online
    ABANDONED_CART_MINUTES: int = 60

    # Pipeline
    CONFIDENCE_THRESHOLD: float = 0.30
    MEMORY_WINDOW: int = 10
    MEMORY_TTL_SECONDS: int = 1800

    # RAG (ChromaDB + BM25)
    CHROMA_PERSIST_PATH: str = "./chroma_data"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    RAG_TOP_K: int = 4
    RAG_CANDIDATES: int = 10      # per retriever (dense and BM25) before fusion
    RAG_MIN_SCORE: float = 0.30   # cosine-similarity floor for a chunk to reach the LLM
    RAG_CHUNK_SIZE: int = 900     # max characters per chunk (FAQ Q/A pairs are kept whole)

    # LLM: Qwen2.5-14B served by vLLM on Kaggle (OpenAI-compatible API, see kaggle-qwen-serving/).
    # Without LLM_BASE_URL + LLM_API_KEY, AURA answers with its template fallback.
    LLM_BASE_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "qwen2.5-14b-instruct"
    LLM_TIMEOUT_SECONDS: int = 60

    # Voice (ElevenLabs speech-to-text + text-to-speech). Voice is disabled when the key is empty.
    ELEVENLABS_API_KEY: str = ""
    ELEVENLABS_VOICE_ID: str = "JBFqnCBsd6RMkjVDRZzb"   # "George" (default voice, free tier OK)
    ELEVENLABS_TTS_MODEL: str = "eleven_flash_v2_5"     # multilingual, low latency
    ELEVENLABS_STT_MODEL: str = "scribe_v1"
    VOICE_STORAGE_PATH: str = "./voice_recordings"
    VOICE_STORE: str = "file"       # "file" (VOICE_STORAGE_PATH) or "db" (Postgres; for hosts with an ephemeral disk)
    VOICE_MAX_BYTES: int = 5 * 1024 * 1024              # ~5 min of opus audio
    VOICE_MAX_TTS_CHARS: int = 1200

    class Config:
        env_file = ".env"
        case_sensitive = True


def normalize_database_url(url: str) -> str:
    """Accept a plain Postgres URL (e.g. the one Neon shows) and adapt it for SQLAlchemy + asyncpg:
    postgres:// -> postgresql+asyncpg://, sslmode=require -> ssl=require, drop channel_binding."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
    if not url.startswith(("postgres://", "postgresql://")):
        return url
    parts = urlsplit(url)
    query = []
    for k, v in parse_qsl(parts.query):
        if k == "sslmode":
            query.append(("ssl", "require" if v in ("require", "verify-full", "verify-ca") else v))
        elif k != "channel_binding":
            query.append((k, v))
    return urlunsplit(("postgresql+asyncpg", parts.netloc, parts.path, urlencode(query), parts.fragment))


@lru_cache()
def get_settings() -> Settings:
    s = Settings()
    s.DATABASE_URL = normalize_database_url(s.DATABASE_URL)
    return s


settings = get_settings()
