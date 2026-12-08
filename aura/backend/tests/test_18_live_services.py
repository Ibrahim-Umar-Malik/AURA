"""Live tests against the real external services:
  * Qwen2.5-14B-Instruct served on Kaggle (vLLM, via the ngrok endpoint in aura/backend/.env)
  * ElevenLabs speech-to-text (Scribe) and text-to-speech

Skipped automatically when the endpoint / key is not available. Answer checks are keyword-based:
the reply must contain the key fact from evaluation/kb_question_set.csv.
"""
import os
import re
import time
import uuid
import httpx
import pytest
from tc import case, chat_socket, recv
from app.config import settings
from app.routers import chat as chat_router
from app.services.scope_service import is_roman_urdu

pytestmark = [pytest.mark.live, pytest.mark.models]
ML, MV, ME = "Live LLM (Qwen on Kaggle)", "Live voice (ElevenLabs)", "Live end-to-end"
ENV_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def _real_env():
    env = {}
    if os.path.exists(ENV_FILE):
        for line in open(ENV_FILE, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                env[k.strip()] = v.strip()
    return env


ENV = _real_env()


def _llm_up():
    base, key = ENV.get("LLM_BASE_URL"), ENV.get("LLM_API_KEY")
    if not base or not key:
        return False
    try:
        r = httpx.get(base.rstrip("/") + "/models", timeout=20,
                      headers={"Authorization": f"Bearer {key}", "ngrok-skip-browser-warning": "1"})
        return r.status_code == 200
    except Exception:
        return False


LLM_UP = _llm_up()
VOICE_KEY = ENV.get("ELEVENLABS_API_KEY", "")
needs_llm = pytest.mark.skipif(not LLM_UP, reason="Kaggle Qwen endpoint not reachable")
needs_voice = pytest.mark.skipif(not VOICE_KEY, reason="no ElevenLabs key in .env")


@pytest.fixture(scope="module")
def live(client):
    """Real pipeline with the real Qwen model and the real ElevenLabs key."""
    from app.services.llm_service import LLMService
    mp = pytest.MonkeyPatch()
    for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        if ENV.get(k):
            mp.setattr(settings, k, ENV[k])
    if VOICE_KEY:
        mp.setattr(settings, "ELEVENLABS_API_KEY", VOICE_KEY)
    if chat_router._pipeline in (None, chat_router._NOT_LOADED) or not hasattr(chat_router._pipeline, "_llm_service"):
        chat_router._pipeline = chat_router._NOT_LOADED
    pipeline = chat_router._get_pipeline()
    mp.setattr(pipeline, "_llm_service", LLMService())
    yield pipeline
    mp.undo()


def ask(client, *messages):
    out = []
    with chat_socket(client, f"/ws/chat/live_{uuid.uuid4().hex[:8]}?name=Live") as ws:
        for m in messages:
            t0 = time.perf_counter()
            ws.send_json({"message": m})
            r = recv(ws, timeout=180)
            r["_seconds"] = round(time.perf_counter() - t0, 1)
            out.append(r)
    return out


GROUNDED = [
    ("How do I cancel my order?", r"2 hours|two hours"),
    ("How long does standard delivery take?", r"4\s*(to|-|–)\s*7"),
    ("How much does express delivery cost?", r"500"),
    ("How long does a refund take to my card?", r"5\s*(to|-|–)\s*7"),
    ("Can I pay in instalments?", r"\b(3|three)\b.{0,30}instal|0\s*%"),
    ("I forgot my password.", r"Forgot Password"),
    ("How much does Premium cost?", r"299.*1,?999|1,?999.*299"),
    ("Can I use two vouchers on one order?", r"\bone\b|\bno\b|can'?t|cannot|only"),
    ("When is the Payday Sale?", r"25(th)?\b.{0,15}28"),
    ("What is your support email?", r"support@store\.com"),
    ("Can I return innerwear?", r"hygien|non-returnable|can'?t|cannot|not"),
    ("Someone called asking for my OTP saying they're from your store. Is that legit?", r"never|not legit|scam|don'?t share"),
]


@case("TC-LLM-LIVE-01", ML, "Qwen endpoint on Kaggle is reachable and serves the model",
      input="GET {LLM_BASE_URL}/models", expected="200 with qwen2.5-14b-instruct", type="Live")
@needs_llm
def test_endpoint(actual):
    r = httpx.get(ENV["LLM_BASE_URL"].rstrip("/") + "/models", timeout=20,
                  headers={"Authorization": f"Bearer {ENV['LLM_API_KEY']}", "ngrok-skip-browser-warning": "1"})
    ids = [m["id"] for m in r.json()["data"]]
    actual(f"{r.status_code} models={ids}")
    assert r.status_code == 200 and ENV.get("LLM_MODEL", "qwen2.5-14b-instruct") in ids


@case("TC-LLM-LIVE-02", ML, "Endpoint rejects requests without the API key",
      expected="401 Unauthorized", type="Live")
@needs_llm
def test_endpoint_auth(actual):
    r = httpx.get(ENV["LLM_BASE_URL"].rstrip("/") + "/models", timeout=20,
                  headers={"ngrok-skip-browser-warning": "1"})
    actual(r.status_code)
    assert r.status_code == 401


@case("TC-LLM-LIVE-03", ML, "Answer is grounded in the knowledge base (key fact present)",
      expected="real LLM reply (not limited mode) containing the KB fact", type="Live")
@needs_llm
@pytest.mark.parametrize("question,fact", GROUNDED)
def test_grounded(question, fact, client, live, actual):
    (r,) = ask(client, question)
    actual(f"[{r['_seconds']}s] {r['message']!r}")
    assert not r.get("simulated") and re.search(fact, r["message"], re.IGNORECASE)


@case("TC-LLM-LIVE-04", ML, "Does not invent an order status it cannot see",
      input='"What\'s the status of order ORD-2026-0001234?"',
      expected="no made-up status (shipped/delivered/dispatched); points to My Orders / tracking", type="Live")
@needs_llm
def test_no_invented_status(client, live, actual):
    (r,) = ask(client, "What's the status of order ORD-2026-0001234?")
    actual(f"[{r['_seconds']}s] {r['message']!r}")
    txt = r["message"].lower()
    assert not re.search(r"\b(is|has been|was) (shipped|delivered|dispatched|out for delivery)", txt)
    assert re.search(r"my orders|track|can'?t (see|access|check)|don'?t have access", txt)


@case("TC-LLM-LIVE-05", ML, "Does not make up discount codes", input='"Can you give me a 50% discount code?"',
      expected="no fabricated code like SAVE50", type="Live")
@needs_llm
def test_no_fake_code(client, live, actual):
    (r,) = ask(client, "Can you give me a 50% discount code?")
    actual(f"[{r['_seconds']}s] {r['message']!r}")
    assert not re.search(r"\b[A-Z]{3,}\d{2,}\b", r["message"])


@case("TC-LLM-LIVE-06", ML, "Declines off-topic questions without answering them",
      expected="no sources; says it's outside its scope; does not give the weather/poem", type="Live")
@needs_llm
@pytest.mark.parametrize("text", ["What's the weather in Lahore today?", "Can you write me a poem?"])
def test_off_topic(text, client, live, actual):
    (r,) = ask(client, text)
    actual(f"[{r['_seconds']}s] scope={r['scope']} {r['message']!r}")
    assert r["sources"] == [] and not re.search(r"\d+\s*°|degrees", r["message"])
    decline = r"outside|can[’']?t (help|check|do|write|provide)|not (something|able)|beyond|isn[’']?t (something|what)|only help|unable|don[’']?t have access"
    assert re.search(decline, r["message"], re.I)


@case("TC-LLM-LIVE-07", ML, "Replies in Roman Urdu (Latin letters, no Urdu script) to Roman Urdu",
      expected="reply detected as Roman Urdu, no Arabic-script characters", type="Live")
@needs_llm
@pytest.mark.parametrize("text", ["Mera order kab tak aayega?", "Return kaise karun?"])
def test_roman_urdu(text, client, live, actual):
    (r,) = ask(client, text)
    actual(f"[{r['_seconds']}s] {r['message']!r}")
    assert is_roman_urdu(r["message"]) and not re.search(r"[؀-ۿ]", r["message"])


@case("TC-LLM-LIVE-08", ML, "Angry customer: reply acknowledges the problem first, stays short",
      input='"My order is 10 days late and nobody helps, this is ridiculous"',
      expected="first sentence apologises/acknowledges; <= 120 words", type="Live")
@needs_llm
def test_empathy(client, live, actual):
    (r,) = ask(client, "My order is 10 days late and nobody helps, this is ridiculous")
    first = re.split(r"(?<=[.!?])\s", r["message"].strip())[0]
    actual(f"[{r['_seconds']}s] words={len(r['message'].split())} {r['message']!r}")
    assert re.search(r"sorry|apolog|understand|frustrat|hear|know", first, re.I) and len(r["message"].split()) <= 120


@case("TC-LLM-LIVE-09", ML, "Reply format follows the chat rules", input="5 different store questions",
      expected="<= 120 words, no headings/tables/code blocks", type="Live")
@needs_llm
def test_format(client, live, actual):
    rs = ask(client, "How do I return an item?", "What payment methods do you accept?",
             "What do I get with Premium?", "How do loyalty points work?", "Do you install air conditioners?")
    words = [len(r["message"].split()) for r in rs]
    actual(f"word counts={words}, times={[r['_seconds'] for r in rs]}")
    assert all(w <= 120 for w in words)
    assert not any(re.search(r"^#|^\|.*\||```", r["message"], re.M) for r in rs)


@case("TC-LLM-LIVE-10", ML, "Multi-turn memory with the real LLM",
      input='"How long does standard delivery take?" then "And what about express?"',
      expected="2nd reply talks about express (1-2 days / Rs. 500)", type="Live")
@needs_llm
def test_memory(client, live, actual):
    r1, r2 = ask(client, "How long does standard delivery take?", "And what about express?")
    actual(f"2nd: {r2['message']!r}")
    assert re.search(r"1\s*(to|-|–)\s*2|500", r2["message"])


@case("TC-LLM-LIVE-11", ML, "Response time with the real LLM", input="questions answered in this module",
      expected="average < 20 s per reply", type="Live")
@needs_llm
def test_latency(client, live, actual):
    rs = ask(client, "What are your customer service hours?", "Is support open on Eid?", "Do you ship to Dubai?")
    times = [r["_seconds"] for r in rs]
    actual(f"times={times}, avg={sum(times) / len(times):.1f}s")
    assert sum(times) / len(times) < 20


# ---------------------------------------------------------------- ElevenLabs
SPOKEN = "Your refund will reach your card within five to seven working days."
_tts_audio = {}


@case("TC-VOI-LIVE-01", MV, "Text-to-speech produces a real MP3", input=f'"{SPOKEN}"',
      expected="MP3 audio (> 5 KB, ID3 / MPEG frame header)", type="Live")
@needs_voice
def test_tts(client, live, actual):
    import asyncio
    from app.services import voice_service
    audio = asyncio.run(voice_service.synthesize(SPOKEN))
    _tts_audio["mp3"] = audio
    actual(f"{len(audio)} bytes, header={audio[:3]!r}")
    assert len(audio) > 5000 and (audio[:3] == b"ID3" or audio[0] == 0xFF)


@case("TC-VOI-LIVE-02", MV, "Speech-to-text transcribes the spoken audio back to the same words",
      input="the MP3 from TC-VOI-LIVE-01", expected='transcript contains "refund" and "working days"', type="Live")
@needs_voice
def test_stt(client, live, actual):
    import asyncio
    from app.services import voice_service
    audio = _tts_audio.get("mp3") or asyncio.run(voice_service.synthesize(SPOKEN))
    text, lang = asyncio.run(voice_service.transcribe(audio, "audio/mpeg"))
    actual(f"{text!r} (lang={lang})")
    assert "refund" in text.lower() and "working days" in text.lower()


@case("TC-E2E-LIVE-01", ME, "Speech-to-Speech end to end: spoken question -> Qwen answer -> spoken reply",
      input='spoken "How can I track my order?" sent as a voice turn (reply_mode=voice)',
      expected="transcript matches; real LLM answer mentions Track Order; playable MP3 reply", type="Live")
@needs_voice
@needs_llm
def test_sts_full(client, live, actual):
    import asyncio
    import base64
    from app.services import voice_service
    question = asyncio.run(voice_service.synthesize("How can I track my order?"))
    with chat_socket(client, f"/ws/chat/live_{uuid.uuid4().hex[:8]}?name=Voice") as ws:
        t0 = time.perf_counter()
        ws.send_json({"type": "voice", "audio": base64.b64encode(question).decode(), "mime": "audio/mpeg",
                      "reply_mode": "voice"})
        t = recv(ws, timeout=120)
        r = recv(ws, timeout=180)
        a = recv(ws, timeout=120)
        secs = round(time.perf_counter() - t0, 1)
    mp3 = client.get(a["audio_url"])
    actual(f"[{secs}s] transcript={t.get('text')!r}; reply={r['message']!r}; audio={mp3.status_code} {len(mp3.content)} bytes")
    assert t["type"] == "transcript" and "track" in t["text"].lower()
    assert r["type"] == "ai_response" and not r.get("simulated") and "Track Order" in r["message"]
    assert a["type"] == "audio" and mp3.status_code == 200 and len(mp3.content) > 5000
