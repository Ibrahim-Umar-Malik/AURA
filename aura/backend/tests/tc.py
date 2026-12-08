"""Test-case metadata for the evaluator report.

    @case("TC-PRE-01", "Preprocessor", "Lowercases text", input='"Hello World"', expected='"hello world"')
    def test_...(actual): ...

`type` is Unit, Integration, System (end-to-end) or Live (real external service).
"""
import json

import anyio


def case(tc_id: str, module: str, title: str, expected: str, input: str = "", type: str = "Unit"):
    def deco(fn):
        fn._tc = {"id": tc_id, "module": module, "title": title, "input": input,
                  "expected": expected, "type": type}
        return fn
    return deco


@__import__("contextlib").contextmanager
def anonymous(client):
    """Send requests without the admin token for the duration of the block."""
    token = client.headers.pop("Authorization", None)
    try:
        yield client
    finally:
        if token:
            client.headers["Authorization"] = token


def recv(ws, timeout: float = 15):
    """receive_json with a timeout, so a missing event fails the test instead of hanging the run."""
    async def _get():
        with anyio.fail_after(timeout):
            return await ws._send_rx.receive()
    message = ws.portal.call(_get)
    ws._raise_on_close(message)
    return json.loads(message.get("text") or message.get("bytes"))


def recv_until(ws, event_type: str, timeout: float = 15, limit: int = 30):
    """Skip events until one of the given type arrives; returns (event, skipped_events)."""
    skipped = []
    for _ in range(limit):
        event = recv(ws, timeout)
        if event.get("type") == event_type:
            return event, skipped
        skipped.append(event)
    raise AssertionError(f"no '{event_type}' event; got {[e.get('type') for e in skipped]}")


class StubPipeline:
    """Stands in for AURAPipeline in WebSocket tests: fast, deterministic replies.
    Message keywords pick the outcome: 'abuse' -> abusive alert, 'human' -> escalation."""

    def __init__(self):
        self.calls = []

    async def process(self, message, session_id, conversation_id, admins_online=False, store=None):
        self.calls.append(message)
        base = {"type": "ai_response", "message": f"AURA reply to: {message}", "intent": "general_inquiry",
                "sentiment": "Neutral", "confidence": 0.82, "intensity": 0.7, "sources": ["Orders and Order Management"],
                "simulated": False, "frustration": {"level": 0.0, "label": "calm", "reasons": []}, "alert": None}
        if "abuse" in message:
            base.update(sentiment="Negative", intensity=0.95, alert="Abusive language",
                        frustration={"level": 3.0, "label": "abusive", "reasons": ["abusive language"]})
        if "human" in message:
            base.update(type="escalation", alert="Customer asked for a human",
                        frustration={"level": 1.0, "label": "calm", "reasons": ["asked for a human"]})
        return base


# ---------------------------------------------------------------- graceful socket close
# Starlette's TestClient cancels the server task right after sending the disconnect, which would
# cut chat.py's disconnect handling (status -> Resolved, hub cleanup) short. Real servers let it
# finish, so these helpers close the socket and wait for the server's own cleanup first.
import contextlib as _contextlib
import time as _time


def _wait(cond, timeout=8):
    end = _time.time() + timeout
    while _time.time() < end:
        if cond():
            return True
        _time.sleep(0.03)
    return False


@_contextlib.contextmanager
def chat_socket(client, url):
    from app.services.live_hub import get_hub
    session = url.split("/ws/chat/", 1)[1].split("?", 1)[0]
    hub = get_hub()
    live = lambda: any(c.session_id == session for c in list(hub.chats.values()))
    with client.websocket_connect(url) as ws:
        try:
            yield ws
        finally:
            _wait(live)
            ws.close(1000)
            _wait(lambda: not live())
            _time.sleep(0.05)


@_contextlib.contextmanager
def agent_socket(client, conversation_id, token):
    from app.services.live_hub import get_hub
    hub = get_hub()
    count = lambda: len(hub.agent_watchers.get(conversation_id, ()))
    with client.websocket_connect(f"/ws/agent/{conversation_id}") as ws:
        ws.send_json({"token": token})
        try:
            yield ws
        finally:
            before = count()
            ws.close(1000)
            _wait(lambda: count() < before)
            _time.sleep(0.15)   # let the [LEFT] log write finish
