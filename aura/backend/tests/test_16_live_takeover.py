"""Admin live monitoring + human takeover: routers/live.py (/ws/admin/live, /ws/agent/{id})."""
import time
import uuid
import pytest
from starlette.websockets import WebSocketDisconnect
from tc import StubPipeline, agent_socket, case, chat_socket, recv, recv_until
from app.routers import chat as chat_router

M = "Live monitoring & takeover"


@pytest.fixture
def stub(monkeypatch):
    s = StubPipeline()
    monkeypatch.setattr(chat_router, "_pipeline", s)
    return s


def admin_ws(client, token):
    ws = client.websocket_connect("/ws/admin/live")
    s = ws.__enter__()
    s.send_json({"token": token})
    return ws, s


def live_conv_id(client, name, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        for c in client.get("/api/live/chats").json():
            if c["customerName"] == name:
                return c["conversationID"]
        time.sleep(0.05)
    raise AssertionError(f"chat for {name} not live")


@case("TC-LIV-01", M, "Admin socket without a valid token is closed", input='{"token": "garbage"} / no token',
      expected="connection closed with code 4401", type="Integration")
@pytest.mark.parametrize("token", ["garbage", ""])
def test_admin_bad_token(token, client, actual):
    with client.websocket_connect("/ws/admin/live") as ws:
        ws.send_json({"token": token})
        with pytest.raises(WebSocketDisconnect) as e:
            recv(ws)
    actual(f"closed code={e.value.code}")
    assert e.value.code == 4401


@case("TC-LIV-02", M, "Signed-in admin receives a snapshot and is told about new customer chats",
      expected="snapshot, then chat_started for the new customer", type="Integration")
def test_admin_snapshot(client, admin_token, stub, actual):
    name = f"Cust-{uuid.uuid4().hex[:5]}"
    ctx, admin = admin_ws(client, admin_token)
    try:
        snap = recv(admin)
        with chat_socket(client, f"/ws/chat/s_{uuid.uuid4().hex[:6]}?name={name}"):
            started, _ = recv_until(admin, "chat_started")
    finally:
        ctx.__exit__(None, None, None)
    actual(f"first={snap['type']}, then chat_started for {started['chat']['customerName']}")
    assert snap["type"] == "snapshot" and started["chat"]["customerName"] == name


@case("TC-LIV-03", M, "Live chat list endpoint shows open chats", input="GET /api/live/chats",
      expected="open chat listed with mode=ai", type="Integration")
def test_live_list(client, stub, actual):
    name = f"List-{uuid.uuid4().hex[:5]}"
    with chat_socket(client, f"/ws/chat/s_{uuid.uuid4().hex[:6]}?name={name}"):
        cid = live_conv_id(client, name)
        chat = next(c for c in client.get("/api/live/chats").json() if c["conversationID"] == cid)
    actual(chat)
    assert chat["mode"] == "ai"


@case("TC-LIV-04", M, "Alert reaches the admin portal when a customer turns abusive",
      input="customer sends an abusive message", expected="admin receives 'alert' with reason 'Abusive language'",
      type="Integration")
def test_alert_reaches_admin(client, admin_token, stub, actual):
    ctx, admin = admin_ws(client, admin_token)
    try:
        recv(admin)
        with chat_socket(client, f"/ws/chat/s_{uuid.uuid4().hex[:6]}?name=Angry") as cust:
            cust.send_json({"message": "abuse abuse"})
            recv(cust)
            alert, _ = recv_until(admin, "alert")
    finally:
        ctx.__exit__(None, None, None)
    actual(alert["chat"]["alert"])
    assert alert["chat"]["alert"]["reason"] == "Abusive language"


@case("TC-LIV-05", M, "Full human takeover flow: take over -> chat -> release -> resolve",
      expected="customer sees agent_joined, agent_message, agent_left, resolved; AURA silent while human is in; "
               "DB: Escalated + handledBy, then Resolved", type="System")
def test_takeover_flow(client, admin_token, stub, run_db, actual):
    from sqlalchemy import select
    from app.database import AsyncSessionLocal
    from app.models.conversation import Conversation, Message
    name = f"Take-{uuid.uuid4().hex[:5]}"
    log = []
    with chat_socket(client, f"/ws/chat/s_{uuid.uuid4().hex[:6]}?name={name}") as cust:
        cust.send_json({"message": "where is my parcel"})
        recv(cust)
        cid = live_conv_id(client, name)
        with agent_socket(client, cid, admin_token) as agent:
            init, _ = recv_until(agent, "init")
            log.append(f"init history={len(init['history'])}")

            agent.send_json({"action": "message", "text": "too early"})
            err, _ = recv_until(agent, "error")
            log.append(f"message before takeover -> {err['message']!r}")

            agent.send_json({"action": "takeover"})
            joined = recv(cust)
            log.append(f"customer <- {joined['type']}")

            calls_before = len(stub.calls)
            cust.send_json({"message": "hello, is someone there?"})
            relayed, _ = recv_until(agent, "message")
            while relayed["message"]["sender"] != "customer":
                relayed, _ = recv_until(agent, "message")
            aura_silent = len(stub.calls) == calls_before
            log.append(f"agent <- customer msg {relayed['message']['text']!r}; AURA silent={aura_silent}")

            agent.send_json({"action": "message", "text": "Hi, I'm checking your parcel now."})
            amsg = recv(cust)
            log.append(f"customer <- {amsg['type']} {amsg['text']!r}")

            agent.send_json({"action": "release"})
            left = recv(cust)
            log.append(f"customer <- {left['type']}")
            cust.send_json({"message": "thanks"})
            back = recv(cust)
            log.append(f"after release AURA replies: {back['type']}")

            async def mid(db):
                return (await db.execute(select(Conversation).where(Conversation.conversationID == cid))).scalar_one()
            async def go_mid():
                async with AsyncSessionLocal() as db:
                    return await mid(db)
            conv_mid = run_db(go_mid)

            agent.send_json({"action": "resolve"})
            resolved = recv(cust)
            log.append(f"customer <- {resolved['type']}")

    async def final():
        async with AsyncSessionLocal() as db:
            conv = (await db.execute(select(Conversation).where(Conversation.conversationID == cid))).scalar_one()
            msgs = (await db.execute(select(Message).where(Message.conversationID == cid)
                                     .order_by(Message.timestamp))).scalars().all()
            return conv, [(m.senderType.value, m.messageText[:40]) for m in msgs]
    conv, msgs = run_db(final)
    log.append(f"DB mid: {conv_mid.status.value}/handledBy={conv_mid.handledBy}; final: {conv.status.value}")
    actual(" ; ".join(log))
    assert joined == {"type": "agent_joined", "agent": "admin"}
    assert aura_silent                            # AURA stayed silent during takeover
    assert amsg["type"] == "agent_message" and amsg["agent"] == "admin"
    assert left["type"] == "agent_left" and back["type"] == "ai_response" and resolved["type"] == "resolved"
    assert conv_mid.status.value == "Escalated" and conv_mid.handledBy == "admin"
    assert conv.status.value == "Resolved"
    assert ("Agent", "Hi, I'm checking your parcel now.") in msgs
    assert any(t.startswith("[JOINED]") for _, t in msgs) and any(t.startswith("[RESOLVED]") for _, t in msgs)


@case("TC-LIV-06", M, "A second admin cannot grab a chat another admin is handling",
      expected="error '<admin> is already handling this chat'", type="Integration")
def test_double_takeover(client, admin_token, stub, actual):
    from app.auth.jwt_handler import create_access_token
    client.post("/api/users/", json={"username": "agent2", "password": "pw", "role": "Agent"})
    other = create_access_token({"sub": "agent2", "role": "Agent"})
    name = f"Dbl-{uuid.uuid4().hex[:5]}"
    with chat_socket(client, f"/ws/chat/s_{uuid.uuid4().hex[:6]}?name={name}") as cust:
        cid = live_conv_id(client, name)
        with agent_socket(client, cid, admin_token) as a1, agent_socket(client, cid, other) as a2:
            recv_until(a1, "init"), recv_until(a2, "init")
            a1.send_json({"action": "takeover"})
            recv(cust)
            a2.send_json({"action": "takeover"})
            err, _ = recv_until(a2, "error")
    actual(err["message"])
    assert err["message"] == "admin is already handling this chat."


@case("TC-LIV-07", M, "Agent closing the tab mid-takeover hands the customer back to AURA",
      expected="customer receives agent_left (agent_disconnected) and AURA answers again", type="Integration")
def test_agent_tab_closed(client, admin_token, stub, actual):
    name = f"Tab-{uuid.uuid4().hex[:5]}"
    with chat_socket(client, f"/ws/chat/s_{uuid.uuid4().hex[:6]}?name={name}") as cust:
        cid = live_conv_id(client, name)
        with agent_socket(client, cid, admin_token) as agent:
            recv_until(agent, "init")
            agent.send_json({"action": "takeover"})
            recv(cust)
        left = recv(cust)
        cust.send_json({"message": "anyone?"})
        reply = recv(cust)
    actual(f"{left}, then {reply['type']}")
    assert left["type"] == "agent_left" and left["reason"] == "agent_disconnected" and reply["type"] == "ai_response"


@case("TC-LIV-08", M, "Agent opening a chat whose customer already left is told so",
      expected="init.chat = null; takeover -> 'The customer has left this chat.'", type="Integration")
def test_customer_gone(client, admin_token, stub, actual):
    name = f"Gone-{uuid.uuid4().hex[:5]}"
    with chat_socket(client, f"/ws/chat/s_{uuid.uuid4().hex[:6]}?name={name}"):
        cid = live_conv_id(client, name)
    time.sleep(0.3)
    with agent_socket(client, cid, admin_token) as agent:
        init, _ = recv_until(agent, "init")
        agent.send_json({"action": "takeover"})
        err, _ = recv_until(agent, "error")
    actual(f"init.chat={init['chat']}, error={err['message']!r}")
    assert init["chat"] is None and err["message"] == "The customer has left this chat."
