"""Sliding-window conversation memory with TTL (FR-C09)."""
import time
import threading
from dataclasses import dataclass, field
from app.config import settings


@dataclass
class MemoryEntry:
    role: str    # "user" | "assistant"
    content: str
    timestamp: float = field(default_factory=time.time)


class ConversationMemory:
    """
    Keeps the last `window` message-pairs per session.
    Entries older than `ttl` seconds are automatically pruned.
    Thread-safe — safe for concurrent WebSocket handlers.
    """

    def __init__(self, window: int | None = None, ttl: int | None = None):
        self.window = window or settings.MEMORY_WINDOW      # default 10
        self.ttl = ttl or settings.MEMORY_TTL_SECONDS       # default 1800 s
        self._store: dict[str, list[MemoryEntry]] = {}
        self._lock = threading.Lock()

    def add(self, session_id: str, role: str, content: str) -> None:
        with self._lock:
            if session_id not in self._store:
                self._store[session_id] = []
            self._store[session_id].append(MemoryEntry(role=role, content=content))
            # Keep at most window*2 raw entries (user + assistant pairs)
            max_entries = self.window * 2
            if len(self._store[session_id]) > max_entries:
                self._store[session_id] = self._store[session_id][-max_entries:]

    def get_history(self, session_id: str) -> list[MemoryEntry]:
        """Return valid (non-expired) entries within the window."""
        with self._lock:
            if session_id not in self._store:
                return []
            now = time.time()
            valid = [e for e in self._store[session_id] if now - e.timestamp < self.ttl]
            self._store[session_id] = valid          # prune expired
            return valid[-(self.window * 2):]

    def format_for_llm(self, session_id: str) -> list[dict]:
        """Return history as list of {role, content} dicts for LangChain."""
        return [
            {"role": e.role, "content": e.content}
            for e in self.get_history(session_id)
        ]


# Module-level singleton
_memory: ConversationMemory | None = None


def get_memory() -> ConversationMemory:
    global _memory
    if _memory is None:
        _memory = ConversationMemory()
    return _memory
