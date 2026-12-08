"""Conversation memory (FR-C09) and analytics cache: services/memory_service.py, cache_service.py"""
import time
from tc import case
from app.services.memory_service import ConversationMemory
from app.services.cache_service import InMemoryCache

M = "Conversation memory"
C = "Analytics cache"


@case("TC-MEM-01", M, "Stores turns in order as {role, content}", input="user 'hi', assistant 'hello'",
      expected="[{user, hi}, {assistant, hello}]")
def test_order(actual):
    m = ConversationMemory(window=5, ttl=60)
    m.add("s", "user", "hi")
    m.add("s", "assistant", "hello")
    h = m.format_for_llm("s")
    actual(h)
    assert h == [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]


@case("TC-MEM-02", M, "Keeps only the last `window` user/assistant pairs",
      input="window=2, 10 messages", expected="4 most recent entries kept")
def test_window(actual):
    m = ConversationMemory(window=2, ttl=60)
    for i in range(10):
        m.add("s", "user" if i % 2 == 0 else "assistant", f"m{i}")
    h = [e["content"] for e in m.format_for_llm("s")]
    actual(h)
    assert h == ["m6", "m7", "m8", "m9"]


@case("TC-MEM-03", M, "Expired entries (older than TTL) are dropped", input="ttl=1 s, wait 1.2 s",
      expected="empty history")
def test_ttl(actual):
    m = ConversationMemory(window=5, ttl=1)
    m.add("s", "user", "old")
    time.sleep(1.2)
    h = m.format_for_llm("s")
    actual(h)
    assert h == []


@case("TC-MEM-04", M, "Sessions are isolated from each other", input="messages in session A only",
      expected="session B history empty")
def test_isolation(actual):
    m = ConversationMemory(window=5, ttl=60)
    m.add("A", "user", "secret order 123")
    h = m.format_for_llm("B")
    actual(h)
    assert h == []


@case("TC-CAC-01", C, "Returns a stored value before it expires", expected="value returned")
def test_cache_hit(actual):
    c = InMemoryCache()
    c.set("k", {"total": 5}, ttl=10)
    v = c.get("k")
    actual(v)
    assert v == {"total": 5}


@case("TC-CAC-02", C, "Expired / missing keys return None", input="ttl=1 s, wait 1.1 s", expected="None")
def test_cache_expiry(actual):
    c = InMemoryCache()
    c.set("k", 1, ttl=1)
    time.sleep(1.1)
    v1, v2 = c.get("k"), c.get("missing")
    actual(f"expired={v1}, missing={v2}")
    assert v1 is None and v2 is None
