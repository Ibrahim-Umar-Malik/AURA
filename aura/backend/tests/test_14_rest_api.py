"""REST API: health, settings, knowledge base, conversations, analytics, reports, voice audio, security.
routers/*.py over a sandbox database seeded with known data."""
import io
import os
import uuid
from datetime import datetime, timedelta
import pytest
from tc import anonymous, case
from app.services.voice_service import audio_url
from app.config import settings

M_SYS, M_SET, M_KB, M_CONV, M_AN, M_REP, M_VOICE, M_SEC = (
    "System API", "Settings API", "Knowledge base API", "Conversations API", "Analytics API",
    "Reports API", "Voice API", "API security")

SEED = {}


@pytest.fixture(scope="module")
def seeded(client, run_db):
    """3 conversations: Resolved (billing, Positive), Flagged (complaint, Negative, voice), Escalated."""
    from app.database import AsyncSessionLocal
    from app.models.conversation import (
        Conversation, ConversationStatus as S, Customer, IntentRecord, Message, SenderType,
        SentimentPolarity as P, SentimentRecord,
    )
    from app.services.voice_service import save_audio

    async def seed():
        async with AsyncSessionLocal() as db:
            cust = Customer(sessionID="sess_seed", name="Seed User")
            db.add(cust)
            await db.flush()
            convs = {}
            for key, status, label, conf, pol in [("resolved", S.RESOLVED, "billing_inquiry", 0.81, P.POSITIVE),
                                                  ("flagged", S.FLAGGED, "complaint", 0.74, P.NEGATIVE),
                                                  ("escalated", S.ESCALATED, "escalation_request", 0.40, P.NEUTRAL)]:
                c = Conversation(customerID=cust.customerID, status=status,
                                 alertReason="Abusive language" if key == "flagged" else None,
                                 alertLevel="abusive" if key == "flagged" else None)
                db.add(c)
                await db.flush()
                m = Message(conversationID=c.conversationID, senderType=SenderType.CUSTOMER,
                            messageText=f"{key} customer message")
                if key == "flagged":
                    m.audioPath = save_audio(c.conversationID, m.messageID, b"OggS-fake", "webm")
                db.add(m)
                await db.flush()
                db.add(IntentRecord(messageID=m.messageID, intentLabel=label, confidenceScore=conf,
                                    modelUsed="facebook/bart-large-mnli"))
                db.add(SentimentRecord(messageID=m.messageID, polarity=pol, intensityScore=0.9))
                db.add(Message(conversationID=c.conversationID, senderType=SenderType.AURA,
                               messageText="AURA reply", timestamp=datetime.utcnow() + timedelta(seconds=1)))
                convs[key] = (c.conversationID, m.messageID)
            await db.commit()
            return convs
    SEED.update(run_db(seed))
    from app.services.cache_service import get_cache
    get_cache()._store.clear()
    return SEED


# ---------------------------------------------------------------- system
@case("TC-API-01", M_SYS, "Health check and root endpoint respond", input="GET /api/health, GET /",
      expected="200 status ok, app AURA", type="Integration")
def test_health(client, actual):
    h, root = client.get("/api/health"), client.get("/")
    actual(f"{h.json()} | {root.json()}")
    assert h.status_code == 200 and h.json()["status"] == "ok" and root.json()["docs"] == "/docs"


@case("TC-API-02", M_SYS, "Database tables are created on startup", expected="all 7 AURA tables exist",
      type="Integration")
def test_tables(client, run_db, actual):
    from app.database import engine

    async def tables():
        async with engine.connect() as conn:
            r = await conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'")
            return {row[0] for row in r}
    t = run_db(tables)
    actual(sorted(t))
    assert {"admin", "customer", "conversation", "message", "intent_record", "sentiment_record",
            "knowledge_base"} <= t


# ---------------------------------------------------------------- settings
@case("TC-API-03", M_SET, "Settings can be read, saved, persisted to file and applied live",
      input="PUT confidence_threshold=0.25, memory_window=8",
      expected="GET returns new values; saved in the database (survives restarts); live config updated", type="Integration")
def test_settings(client, run_db, actual):
    from sqlalchemy import select
    from app.database import AsyncSessionLocal
    from app.routers.settings_router import AppSetting
    old = client.get("/api/settings/").json()
    r = client.put("/api/settings/", json={"confidence_threshold": 0.25, "memory_window": 8})
    after = client.get("/api/settings/").json()

    async def stored():
        async with AsyncSessionLocal() as db:
            row = (await db.execute(select(AppSetting).where(AppSetting.key == "pipeline"))).scalar_one_or_none()
            return row.value if row else None
    saved = run_db(stored)
    actual(f"before={old}, after={after}, live threshold={settings.CONFIDENCE_THRESHOLD}, stored={saved}")
    try:
        assert r.status_code == 200 and after == {"confidence_threshold": 0.25, "memory_window": 8}
        assert settings.CONFIDENCE_THRESHOLD == 0.25 and settings.MEMORY_WINDOW == 8
        assert saved and '"confidence_threshold": 0.25' in saved
    finally:
        client.put("/api/settings/", json=old)


@case("TC-API-04", M_SET, "Invalid settings are rejected", input='confidence_threshold="high"', expected="422",
      type="Integration")
def test_settings_invalid(client, actual):
    r = client.put("/api/settings/", json={"confidence_threshold": "high", "memory_window": 8})
    actual(r.status_code)
    assert r.status_code == 422


# ---------------------------------------------------------------- knowledge base
@case("TC-API-05", M_KB, "Lists the knowledge-base documents with chunk counts", input="GET /api/knowledge/",
      expected="14 documents, each with chunkCount > 0", type="Integration")
def test_kb_list(client, actual):
    docs = client.get("/api/knowledge/").json()
    actual(f"{len(docs)} docs, e.g. {[(d['title'], d['chunkCount']) for d in docs[:3]]}")
    assert len(docs) >= 14 and all(d["chunkCount"] > 0 for d in docs[:14])


@case("TC-API-06", M_KB, "Uploading a document indexes it in the background and makes it searchable",
      input="POST /api/knowledge/ 'Eid Sale Policy' .txt",
      expected="200; chunkCount updated > 0; retrieval finds it; DELETE removes it", type="Integration")
def test_kb_upload_delete(client, actual):
    from app.services.rag_service import get_retriever
    content = b"EID SALE\n--------\nDuring the Eid sale every order above Rs. 5000 gets free express delivery."
    r = client.post("/api/knowledge/", data={"title": "Eid Sale Policy", "category": "Promotions"},
                    files={"file": ("eid_sale.txt", io.BytesIO(content), "text/plain")})
    doc = r.json()
    listed = {d["documentID"]: d for d in client.get("/api/knowledge/").json()}
    found = get_retriever().retrieve("free express delivery in the Eid sale")
    d = client.delete(f"/api/knowledge/{doc['documentID']}")
    gone = doc["documentID"] not in {x["documentID"] for x in client.get("/api/knowledge/").json()}
    after = [c.chunk_id for c in get_retriever().retrieve("free express delivery in the Eid sale")]
    actual(f"upload={r.status_code}, chunks={listed[doc['documentID']]['chunkCount']}, "
           f"top hit={found[0].source if found else None}, delete={d.status_code}, removed={gone}")
    assert r.status_code == 200 and listed[doc["documentID"]]["chunkCount"] > 0
    assert found and found[0].chunk_id.startswith(doc["documentID"])
    assert d.status_code == 200 and gone and not any(c.startswith(doc["documentID"]) for c in after)
    os.remove(os.path.join("uploads", "eid_sale.txt"))


@case("TC-API-07", M_KB, "Deleting an unknown document returns 404", expected="404", type="Integration")
def test_kb_delete_404(client, actual):
    r = client.delete(f"/api/knowledge/{uuid.uuid4()}")
    actual(r.status_code)
    assert r.status_code == 404


@case("TC-API-08", M_KB, "Upload without a file is rejected", expected="422", type="Integration")
def test_kb_upload_missing(client, actual):
    r = client.post("/api/knowledge/", data={"title": "x", "category": "y"})
    actual(r.status_code)
    assert r.status_code == 422


# ---------------------------------------------------------------- conversations
@case("TC-API-09", M_CONV, "Conversation log list shows status, top intent and latest sentiment",
      input="GET /api/conversations/summary/list", expected="seeded conversations with intent + sentiment", type="Integration")
def test_conv_list(client, seeded, actual):
    rows = {r["conversationID"]: r for r in client.get("/api/conversations/summary/list?page_size=100").json()}
    flagged = rows[seeded["flagged"][0]]
    actual(f"{len(rows)} rows; flagged row: status={flagged['status']}, intent={flagged['topIntent']}, "
           f"sentiment={flagged['sentiment']}")
    assert flagged["status"] == "Flagged" and flagged["topIntent"] == "complaint" and flagged["sentiment"] == "Negative"


@case("TC-API-10", M_CONV, "Conversation list can be filtered by status and paginated",
      input="status=Escalated; page_size=1", expected="only Escalated rows; 1 row per page", type="Integration")
def test_conv_filter(client, seeded, actual):
    esc = client.get("/api/conversations/summary/list?status=Escalated").json()
    page = client.get("/api/conversations/summary/list?page_size=1").json()
    bad = client.get("/api/conversations/summary/list?status=Bogus")
    actual(f"escalated={len(esc)} (statuses {set(r['status'] for r in esc)}), page size={len(page)}, bad status={bad.status_code}")
    assert esc and all(r["status"] == "Escalated" for r in esc) and len(page) == 1 and bad.status_code == 400


@case("TC-API-11", M_CONV, "Conversation detail shows every message with intent, sentiment, alert and audio link",
      input="GET /api/conversations/{flagged id}", expected="2 messages; customer msg has intent/sentiment/audioUrl; alertReason set",
      type="Integration")
def test_conv_detail(client, seeded, actual):
    d = client.get(f"/api/conversations/{seeded['flagged'][0]}").json()
    m = d["messages"][0]
    actual(f"messages={len(d['messages'])}, first={m['senderType']}/{m['intent']}/{m['sentiment']}/{m['audioUrl']}, "
           f"alert={d['alertReason']}")
    assert len(d["messages"]) == 2 and m["intent"] == "complaint" and m["sentiment"] == "Negative"
    assert m["audioUrl"] == audio_url(seeded['flagged'][1]) and d["alertReason"] == "Abusive language"


@case("TC-API-12", M_CONV, "Admin can change a conversation's status", input="PATCH status=Resolved",
      expected="200 and status Resolved", type="Integration")
def test_conv_patch(client, seeded, actual):
    cid = seeded["escalated"][0]
    r = client.patch(f"/api/conversations/{cid}", json={"status": "Resolved"})
    actual(f"{r.status_code} {r.json()['status']}")
    assert r.status_code == 200 and r.json()["status"] == "Resolved"
    client.patch(f"/api/conversations/{cid}", json={"status": "Escalated"})


@case("TC-API-13", M_CONV, "Unknown conversation / invalid status are rejected",
      expected="GET unknown -> 404; PATCH status 'Done' -> 422", type="Integration")
def test_conv_errors(client, seeded, actual):
    a = client.get(f"/api/conversations/{uuid.uuid4()}").status_code
    b = client.patch(f"/api/conversations/{seeded['resolved'][0]}", json={"status": "Done"}).status_code
    actual(f"unknown={a}, invalid status={b}")
    assert a == 404 and b == 422


# ---------------------------------------------------------------- analytics
@case("TC-API-14", M_AN, "Dashboard summary counts conversations, flags, intents and sentiment",
      input="GET /api/analytics/?period=weekly",
      expected="totals match DB; top intents include complaint; 7-day sentiment trend; avg sentiment in 0..1",
      type="Integration")
def test_analytics(client, seeded, run_db, actual):
    from sqlalchemy import func, select
    from app.database import AsyncSessionLocal
    from app.models.conversation import Conversation

    async def total():
        async with AsyncSessionLocal() as db:
            return (await db.execute(select(func.count(Conversation.conversationID)))).scalar()
    from app.services.cache_service import get_cache
    get_cache()._store.clear()
    a = client.get("/api/analytics/?period=weekly").json()
    actual(f"total={a['totalConversations']}, flagged={a['flaggedCount']}, unresolved={a['unresolvedCount']}, "
           f"avg={a['avgSentimentScore']}, intents={[i['label'] for i in a['topIntents']]}, trend days={len(a['sentimentTrend'])}")
    assert a["totalConversations"] == run_db(total) and a["flaggedCount"] >= 1
    assert "complaint" in [i["label"] for i in a["topIntents"]] and len(a["sentimentTrend"]) == 7
    assert 0 <= a["avgSentimentScore"] <= 1 and a["sentimentTrend"][-1]["negative"] >= 1


@case("TC-API-15", M_AN, "Detailed analytics: resolution rate, escalations, messages, high-confidence rate",
      input="GET /api/analytics/detail", expected="resolutionRate = resolved/total*100; counts >= seeded", type="Integration")
def test_analytics_detail(client, seeded, actual):
    from app.services.cache_service import get_cache
    get_cache()._store.clear()
    d = client.get("/api/analytics/detail?period=weekly").json()
    actual(d)
    assert d["resolutionRate"] == round(d["resolvedCount"] / d["totalConversations"] * 100, 1)
    assert d["escalatedCount"] >= 1 and d["totalMessages"] >= 6 and 0 <= d["intentHighConfidenceRate"] <= 100


@case("TC-API-16", M_AN, "Analytics are cached (second call served from cache)",
      expected="cache key analytics:daily:False present after first call", type="Integration")
def test_analytics_cache(client, seeded, actual):
    from app.services.cache_service import get_cache
    get_cache()._store.clear()
    client.get("/api/analytics/?period=daily")
    hit = get_cache().get("analytics:daily:False")
    actual(f"cached={hit is not None}")
    assert hit is not None


@case("TC-API-17", M_AN, "Invalid analytics period is rejected", input="period=yearly", expected="422", type="Integration")
def test_analytics_bad_period(client, actual):
    r = client.get("/api/analytics/?period=yearly")
    actual(r.status_code)
    assert r.status_code == 422


# ---------------------------------------------------------------- reports
@case("TC-API-18", M_REP, "PDF analytics report is generated", input="GET /api/reports/pdf?period=monthly",
      expected="200 application/pdf, starts with %PDF, attachment filename", type="Integration")
def test_pdf(client, seeded, actual):
    r = client.get("/api/reports/pdf?period=monthly")
    actual(f"{r.status_code} {r.headers['content-type']} {len(r.content)} bytes, {r.headers['content-disposition']}")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "AURA_Report_monthly" in r.headers["content-disposition"]


@case("TC-API-19", M_REP, "CSV export of conversations (optionally filtered)", input="GET /api/reports/csv?status=Flagged",
      expected="CSV header + only Flagged rows", type="Integration")
def test_csv(client, seeded, actual):
    r = client.get("/api/reports/csv?status=Flagged")
    lines = r.text.strip().splitlines()
    actual(f"{r.headers['content-type']}, header={lines[0]}, rows={len(lines) - 1}")
    assert lines[0].startswith("conversationID,customerID,status") and len(lines) >= 2
    assert all(",Flagged," in l for l in lines[1:])


# ---------------------------------------------------------------- voice API
@case("TC-API-20", M_VOICE, "Voice status tells the UI whether to show the mic", input="GET /api/voice/status",
      expected='{"enabled": true}', type="Integration")
def test_voice_status(client, actual):
    r = client.get("/api/voice/status").json()
    actual(r)
    assert r == {"enabled": True}


@case("TC-API-21", M_VOICE, "Stored voice recording is streamed with the right media type",
      input="GET /api/voice/audio/{message id}", expected="200 audio/webm with the saved bytes", type="Integration")
def test_voice_audio(client, seeded, actual):
    r = client.get(audio_url(seeded['flagged'][1]))
    actual(f"{r.status_code} {r.headers['content-type']} {r.content!r}")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/webm" and r.content == b"OggS-fake"


@case("TC-API-22", M_VOICE, "Audio is refused for text-only/unknown messages and for unsigned or forged links",
      expected="404 in all four cases", type="Integration")
def test_voice_audio_404(client, seeded, actual):
    a = client.get(audio_url(seeded['resolved'][1])).status_code
    b = client.get(audio_url(str(uuid.uuid4()))).status_code
    c = client.get(f"/api/voice/audio/{seeded['flagged'][1]}").status_code               # unsigned link
    d = client.get(f"/api/voice/audio/{seeded['flagged'][1]}?sig=forged").status_code    # forged signature
    actual(f"text-only={a}, unknown={b}, unsigned={c}, forged={d}")
    assert a == 404 and b == 404 and c == 404 and d == 404


@case("TC-API-23", M_VOICE, "Audio endpoint refuses files outside the recordings folder (path traversal guard)",
      input="message whose audioPath points to aura_test.db", expected="404, file not served", type="Integration")
def test_voice_traversal(client, run_db, actual):
    from app.database import AsyncSessionLocal
    from app.models.conversation import Message, SenderType

    async def evil():
        async with AsyncSessionLocal() as db:
            m = Message(conversationID=SEED["resolved"][0], senderType=SenderType.CUSTOMER, messageText="x",
                        audioPath=os.path.join(settings.VOICE_STORAGE_PATH, "..", "aura_test.db"))
            db.add(m)
            await db.commit()
            return m.messageID
    r = client.get(audio_url(run_db(evil)))
    actual(r.status_code)
    assert r.status_code == 404


# ---------------------------------------------------------------- security
@case("TC-SEC-01", M_SEC, "Admin-only REST endpoints reject requests without a login token",
      expected="401/403 when no Authorization header is sent", type="Integration")
@pytest.mark.parametrize("method,path", [
    ("GET", "/api/analytics/"), ("GET", "/api/conversations/summary/list"), ("GET", "/api/knowledge/"),
    ("PUT", "/api/settings/"), ("GET", "/api/reports/csv"), ("POST", "/api/users/"),
])
def test_requires_auth(method, path, client, actual):
    body = {"confidence_threshold": 0.3, "memory_window": 10} if path == "/api/settings/" else \
        {"username": f"anon{uuid.uuid4().hex[:6]}", "password": "x", "role": "Admin"} if path == "/api/users/" else None
    with anonymous(client):
        r = client.request(method, path, json=body)
    actual(f"{method} {path} without token -> {r.status_code}")
    assert r.status_code in (401, 403)


@case("TC-SEC-02", M_SEC, "CORS allows the AURA frontend origin only", input="Origin localhost:3000 vs evil.com",
      expected="frontend origin echoed; other origin not allowed", type="Integration")
def test_cors(client, actual):
    ok = client.options("/api/health", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"})
    bad = client.options("/api/health", headers={"Origin": "http://evil.com", "Access-Control-Request-Method": "GET"})
    actual(f"frontend -> {ok.headers.get('access-control-allow-origin')}, evil -> {bad.headers.get('access-control-allow-origin')}")
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert bad.headers.get("access-control-allow-origin") is None
