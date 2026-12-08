"""In-process TTL cache for analytics queries."""
import time
import threading
from typing import Any


class InMemoryCache:
    """Thread-safe TTL cache backed by a plain dict."""

    def __init__(self, default_ttl: int = 300):
        self.default_ttl = default_ttl
        self._store: dict[str, tuple[Any, float]] = {}   # key → (value, expires_at)
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if time.time() > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        expires_at = time.time() + (ttl or self.default_ttl)
        with self._lock:
            self._store[key] = (value, expires_at)


# Module-level singleton
_cache: InMemoryCache | None = None


def get_cache() -> InMemoryCache:
    global _cache
    if _cache is None:
        _cache = InMemoryCache(default_ttl=300)
    return _cache
