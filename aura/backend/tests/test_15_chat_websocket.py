"""Customer chat WebSocket /ws/chat/{session}: routers/chat.py

Text turns, voice turns (Speech-to-Text and Speech-to-Speech), persistence, alerts and disconnects.
The AI pipeline is a stub here (real pipeline: test_17); ElevenLabs is mocked (live: test_18).
"""
import base64
import time
import uuid
import pytest
from tc import StubPipeline, agent_socket, case, chat_socket, recv, recv_until
from app.config import settings
from app.routers import chat as chat_router
from app.services import voice_service

M, MV = "Chat WebSocket", "Voice chat"
AUDIO = base64.b64encode(b"\x1aE\xdf\xa3fake-webm-audio" * 20).decode()


@pytest.fixture
def stub(monkeypatch):
    s = StubPipeline()
    monkeypatch.setattr(chat_router, "_pipeline", s)
    return s


@pytest.fixture
def fake_voice(monkeypatch):
    calls = {"stt": 0, "tts": []}

    async def transcribe(audio, mime):
        calls["stt"] += 1
        return "where is my order", "en"

    async def synthesize(text):
        calls["tts"].append(text)
        return b"ID3-fake-mp3"
    monkeypatch.setattr(voice_service, "transcribe", transcribe)
    monkeypatch.setattr(voice_service, "synthesize", synthesize)
    return calls


def db_query(run_db, fn):
    from app.database import AsyncSessionLocal

    async def go():
        async with AsyncSessionLocal() as db:
            return await fn(db)
    return run_db(go)


def conversation_of(run_db, session):
    from sqlalchemy import select
    from app.models.conversation import Conversation, Customer

    async def q(db):
        return (await db.execute(select(Conversation).join(Customer).where(Customer.sessionID == session)
                                 .order_by(Conversation.startTime.desc()))).scalars().first()
    return db_query(run_db, q)


def wait_status(run_db, session, status, timeout=5):
    end = time.time() + timeout
    conv = None
    while time.time() < end:
        conv = conversation_of(run_db, session)
        if conv and conv.status.value == status:
            break
        time.sleep(0.1)
    return conv


@case("TC-WS-01", M, "Customer text message gets an AI reply over the WebSocket",
      input='{"message": "Where is my order?"}', expected="ai_response with message, intent, sentiment, sources, message_id",
      type="Integration")
def test_text_turn(client, stub, actual):
    with chat_socket(client, f"/ws/chat/sess_{uuid.uuid4().hex[:8]}?name=Ali") as ws:
        ws.send_json({"message": "Where is my order?"})
        r = recv(ws)
    actual({k: r.get(k) for k in ("type", "message", "intent", "sentiment", "sources", "audio_pending")})
    assert r["type"] == "ai_response" and r["message"] == "AURA reply to: Where is my order?"
    assert r["message_id"] and r["audio_pending"] is False


@case("TC-WS-02", M, "Messages, intent and sentiment are saved to the database",
      expected="Customer + AURA messages; IntentRecord and SentimentRecord linked to the customer message",
      type="Integration")
def test_persistence(client, stub, run_db, actual):
    from sqlalchemy import select
    from app.models.conversation import IntentRecord, Message, SentimentRecord
    session = f"sess_{uuid.uuid4().hex[:8]}"
    with chat_socket(client, f"/ws/chat/{session}?name=Sana") as ws:
        ws.send_json({"message": "refund status please"})
        recv(ws)
    conv = conversation_of(run_db, session)   # after close: all commits for the turn are done

    async def q(db):
        msgs = (await db.execute(select(Message).where(Message.conversationID == conv.conversationID)
                                 .order_by(Message.timestamp))).scalars().all()
        intent = (await db.execute(select(IntentRecord).where(IntentRecord.messageID == msgs[0].messageID))).scalar_one()
        sent = (await db.execute(select(SentimentRecord).where(SentimentRecord.messageID == msgs[0].messageID))).scalar_one()
        return msgs, intent, sent
    msgs, intent, sent = db_query(run_db, q)
    actual(f"messages={[(m.senderType.value, m.messageText) for m in msgs]}, intent={intent.intentLabel}/"
           f"{intent.confidenceScore}, sentiment={sent.polarity.value}/{sent.intensityScore}")
    assert [m.senderType.value for m in msgs] == ["Customer", "AURA"]
    assert intent.intentLabel == "general_inquiry" and sent.polarity.value == "Neutral"


@case("TC-WS-03", M, "Customer name from the login page is stored", input="?name=Bilal",
      expected="customer.name = Bilal", type="Integration")
def test_customer_name(client, stub, run_db, actual):
    from sqlalchemy import select
    from app.models.conversation import Customer
    session = f"sess_{uuid.uuid4().hex[:8]}"
    with chat_socket(client, f"/ws/chat/{session}?name=Bilal"):
        pass

    async def q(db):
        return (await db.execute(select(Customer).where(Customer.sessionID == session))).scalar_one()
    actual(db_query(run_db, q).name)
    assert db_query(run_db, q).name == "Bilal"


@case("TC-WS-04", M, "Several messages in one chat stay in the same conversation",
      input="3 messages", expected="3 replies, 6 messages in one conversation", type="Integration")
def test_multi_turn(client, stub, run_db, actual):
    from sqlalchemy import func, select
    from app.models.conversation import Message
    session = f"sess_{uuid.uuid4().hex[:8]}"
    with chat_socket(client, f"/ws/chat/{session}") as ws:
        replies = []
        for m in ["hi", "track order", "thanks"]:
            ws.send_json({"message": m})
            replies.append(recv(ws)["message"])
    conv = conversation_of(run_db, session)   # after close: the last reply's DB commit has finished

    async def q(db):
        return (await db.execute(select(func.count()).where(Message.conversationID == conv.conversationID))).scalar()
    n = db_query(run_db, q)
    actual(f"replies={len(replies)}, stored messages={n}")
    assert len(replies) == 3 and n == 6


@case("TC-WS-05", M, "Frustration alert flags the conversation in the DB", input='message containing abuse',
      expected="status=Flagged, alertLevel=abusive, alertReason='Abusive language'", type="Integration")
def test_alert_flags(client, stub, run_db, actual):
    session = f"sess_{uuid.uuid4().hex[:8]}"
    with chat_socket(client, f"/ws/chat/{session}") as ws:
        ws.send_json({"message": "this is abuse"})
        recv(ws)
    conv = wait_status(run_db, session, "Flagged")
    actual(f"status={conv.status.value}, level={conv.alertLevel}, reason={conv.alertReason}")
    assert conv.status.value == "Flagged" and conv.alertLevel == "abusive" and conv.alertReason == "Abusive language"


@case("TC-WS-06", M, "Asking for a human marks the conversation Escalated", input='"talk to a human"',
      expected="type=escalation; status=Escalated", type="Integration")
def test_escalated(client, stub, run_db, actual):
    session = f"sess_{uuid.uuid4().hex[:8]}"
    with chat_socket(client, f"/ws/chat/{session}") as ws:
        ws.send_json({"message": "talk to a human"})
        r = recv(ws)
    conv = wait_status(run_db, session, "Escalated")
    actual(f"type={r['type']}, status={conv.status.value}")
    assert r["type"] == "escalation" and conv.status.value == "Escalated"


@case("TC-WS-07", M, "Closing the chat resolves a normal conversation and stamps the end time",
      expected="status=Resolved, endTime set", type="Integration")
def test_disconnect(client, stub, run_db, actual):
    session = f"sess_{uuid.uuid4().hex[:8]}"
    with chat_socket(client, f"/ws/chat/{session}") as ws:
        ws.send_json({"message": "ok thanks"})
        recv(ws)
    conv = wait_status(run_db, session, "Resolved")
    actual(f"status={conv.status.value}, endTime={conv.endTime}")
    assert conv.status.value == "Resolved" and conv.endTime is not None


@case("TC-WS-08", M, "If the AI models fail to load, the customer gets an honest apology",
      expected="honest apology pointing to the Help page, simulated=True", type="Integration")
def test_pipeline_down(client, monkeypatch, actual):
    import time
    monkeypatch.setattr(chat_router, "_pipeline", None)
    monkeypatch.setattr(chat_router, "_failed_at", time.time())   # failed just now: no retry yet
    with chat_socket(client, f"/ws/chat/sess_{uuid.uuid4().hex[:8]}") as ws:
        ws.send_json({"message": "hello"})
        r = recv(ws)
    actual(r["message"])
    assert "trouble starting up" in r["message"] and "Help page" in r["message"] and r["simulated"] is True


# ---------------------------------------------------------------- voice turns
@case("TC-WS-09", MV, "Speech-to-Text: voice message is transcribed, answered in text, recording saved",
      input='{"type":"voice", audio, reply_mode:"text"}',
      expected="transcript event (text + audio_url), then ai_response without audio; recording playable",
      type="Integration")
def test_voice_stt(client, stub, fake_voice, actual):
    with chat_socket(client, f"/ws/chat/sess_{uuid.uuid4().hex[:8]}") as ws:
        ws.send_json({"type": "voice", "audio": AUDIO, "mime": "audio/webm;codecs=opus", "reply_mode": "text"})
        t = recv(ws)
        r = recv(ws)
    audio = client.get(t["audio_url"])
    actual(f"transcript={t['text']!r}, reply={r['message']!r}, audio_pending={r['audio_pending']}, "
           f"recording={audio.status_code} {audio.headers.get('content-type')}, tts calls={len(fake_voice['tts'])}")
    assert t["type"] == "transcript" and t["text"] == "where is my order"
    assert r["type"] == "ai_response" and r["audio_pending"] is False and not fake_voice["tts"]
    assert audio.status_code == 200 and audio.headers["content-type"] == "audio/webm"
    assert stub.calls[-1] == "where is my order"


@case("TC-WS-10", MV, "Speech-to-Speech: reply text arrives first, then the spoken MP3",
      input='reply_mode:"voice"', expected="transcript -> ai_response(audio_pending=true) -> audio event with playable MP3",
      type="Integration")
def test_voice_sts(client, stub, fake_voice, actual):
    with chat_socket(client, f"/ws/chat/sess_{uuid.uuid4().hex[:8]}") as ws:
        ws.send_json({"type": "voice", "audio": AUDIO, "mime": "audio/webm", "reply_mode": "voice"})
        events = [recv(ws), recv(ws), recv(ws)]
    mp3 = client.get(events[2]["audio_url"])
    actual(f"events={[e['type'] for e in events]}, tts text={fake_voice['tts']}, mp3={mp3.status_code} "
           f"{mp3.headers.get('content-type')}")
    assert [e["type"] for e in events] == ["transcript", "ai_response", "audio"]
    assert events[1]["audio_pending"] is True and events[2]["message_id"] == events[1]["message_id"]
    assert mp3.status_code == 200 and mp3.headers["content-type"] == "audio/mpeg" and mp3.content == b"ID3-fake-mp3"


@case("TC-WS-11", MV, "Bad voice input gives a clear error and the chat keeps working",
      expected="voice_error for each; next text message still answered", type="Integration")
@pytest.mark.parametrize("payload,why", [
    ({"type": "voice", "audio": ""}, "empty recording"),
    ({"type": "voice", "audio": "%%%not-base64%%%"}, "corrupt data"),
])
def test_voice_bad_input(payload, why, client, stub, fake_voice, actual):
    with chat_socket(client, f"/ws/chat/sess_{uuid.uuid4().hex[:8]}") as ws:
        ws.send_json(payload)
        e = recv(ws)
        ws.send_json({"message": "still there?"})
        r = recv(ws)
    actual(f"{e['type']}: {e['message']!r}; then {r['type']}")
    assert e["type"] == "voice_error" and r["type"] == "ai_response"


@case("TC-WS-12", MV, "Over-long recordings are refused", input=f"audio larger than VOICE_MAX_BYTES",
      expected='voice_error "too long"', type="Integration")
def test_voice_too_long(client, stub, fake_voice, monkeypatch, actual):
    monkeypatch.setattr(settings, "VOICE_MAX_BYTES", 100)
    with chat_socket(client, f"/ws/chat/sess_{uuid.uuid4().hex[:8]}") as ws:
        ws.send_json({"type": "voice", "audio": AUDIO})
        e = recv(ws)
    actual(e["message"])
    assert e["type"] == "voice_error" and "too long" in e["message"]


@case("TC-WS-13", MV, "Silent recording (empty transcript) is reported", input="STT returns ''",
      expected='voice_error "couldn\'t hear anything"', type="Integration")
def test_voice_silence(client, stub, monkeypatch, actual):
    async def silent(audio, mime):
        return "", None
    monkeypatch.setattr(voice_service, "transcribe", silent)
    with chat_socket(client, f"/ws/chat/sess_{uuid.uuid4().hex[:8]}") as ws:
        ws.send_json({"type": "voice", "audio": AUDIO})
        e = recv(ws)
    actual(e["message"])
    assert e["type"] == "voice_error" and "couldn't hear" in e["message"]


@case("TC-WS-14", MV, "Speech service failure: STT error -> voice_error; TTS error -> audio_error (text reply kept)",
      expected="voice_error for STT failure; ai_response then audio_error for TTS failure", type="Integration")
def test_voice_service_errors(client, stub, monkeypatch, actual):
    async def stt_fail(audio, mime):
        raise voice_service.VoiceError("Sorry, I couldn't process that recording. Please try again.")

    async def stt_ok(audio, mime):
        return "hello", "en"

    async def tts_fail(text):
        raise voice_service.VoiceError("Sorry, I couldn't generate the spoken reply.")
    monkeypatch.setattr(voice_service, "transcribe", stt_fail)
    with chat_socket(client, f"/ws/chat/sess_{uuid.uuid4().hex[:8]}") as ws:
        ws.send_json({"type": "voice", "audio": AUDIO, "reply_mode": "voice"})
        e1 = recv(ws)
        monkeypatch.setattr(voice_service, "transcribe", stt_ok)
        monkeypatch.setattr(voice_service, "synthesize", tts_fail)
        ws.send_json({"type": "voice", "audio": AUDIO, "reply_mode": "voice"})
        events = [recv(ws), recv(ws), recv(ws)]
    actual(f"STT fail -> {e1['type']}; TTS fail -> {[e['type'] for e in events]}")
    assert e1["type"] == "voice_error"
    assert [e["type"] for e in events] == ["transcript", "ai_response", "audio_error"]
