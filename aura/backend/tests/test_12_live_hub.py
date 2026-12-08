"""Live hub (admin monitoring + human takeover state): services/live_hub.py"""
import asyncio
from tc import case
from app.services.live_hub import AI, HUMAN, LiveHub

M = "Live hub"


class FakeWS:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    async def send_json(self, event):
        if self.fail:
            raise RuntimeError("socket closed")
        self.sent.append(event)

    def types(self):
        return [e["type"] for e in self.sent]


def run(coro):
    return asyncio.run(coro)


@case("TC-HUB-01", M, "New customer chat is announced to admins", expected="admin receives chat_started with the customer name")
def test_register(actual):
    hub, admin, cust = LiveHub(), FakeWS(), FakeWS()

    async def go():
        await hub.add_admin_listener(admin)
        await hub.register_customer("c1", "s1", "Ali", cust)
    run(go())
    actual(admin.sent)
    assert admin.types() == ["snapshot", "chat_started"] and admin.sent[1]["chat"]["customerName"] == "Ali"


@case("TC-HUB-02", M, "Admin joining gets a snapshot of current chats", expected="snapshot with 1 chat")
def test_snapshot(actual):
    hub, admin = LiveHub(), FakeWS()

    async def go():
        await hub.register_customer("c1", "s1", "Sara", FakeWS())
        await hub.add_admin_listener(admin)
    run(go())
    actual(admin.sent[0])
    assert admin.sent[0]["type"] == "snapshot" and len(admin.sent[0]["chats"]) == 1


@case("TC-HUB-03", M, "Messages reach agents watching that chat and update the admin list",
      expected="agent gets 'message'; admin gets 'chat_updated' with last message")
def test_record_message(actual):
    hub, admin, agent = LiveHub(), FakeWS(), FakeWS()

    async def go():
        await hub.register_customer("c1", "s1", "Ali", FakeWS())
        await hub.add_admin_listener(admin)
        await hub.add_agent_watcher("c1", agent)
        await hub.record_message("c1", "customer", "where is my order?", "m1")
    run(go())
    actual(f"agent={agent.types()}, admin={admin.types()}")
    assert agent.sent[0]["message"]["text"] == "where is my order?"
    assert admin.sent[-1]["type"] == "chat_updated" and admin.sent[-1]["chat"]["lastMessage"]["text"] == "where is my order?"


@case("TC-HUB-04", M, "Take over switches the chat to human mode and tells the customer",
      expected="mode=human, customer receives agent_joined")
def test_takeover(actual):
    hub, cust = LiveHub(), FakeWS()

    async def go():
        await hub.register_customer("c1", "s1", "Ali", cust)
        return await hub.take_over("c1", "admin")
    ok = run(go())
    actual(f"ok={ok}, mode={hub.chats['c1'].mode}, customer events={cust.types()}")
    assert ok and hub.is_human_mode("c1") and cust.sent[-1] == {"type": "agent_joined", "agent": "admin"}


@case("TC-HUB-05", M, "Release hands the chat back to AURA", expected="mode=ai, customer receives agent_left")
def test_release(actual):
    hub, cust = LiveHub(), FakeWS()

    async def go():
        await hub.register_customer("c1", "s1", "Ali", cust)
        await hub.take_over("c1", "admin")
        await hub.release("c1", "admin")
    run(go())
    actual(f"mode={hub.chats['c1'].mode}, last event={cust.sent[-1]}")
    assert hub.chats["c1"].mode == AI and cust.sent[-1]["type"] == "agent_left"


@case("TC-HUB-06", M, "If the agent closes their tab mid-takeover, AURA resumes automatically",
      expected="mode back to ai with reason agent_disconnected")
def test_agent_disconnect(actual):
    hub, cust, agent = LiveHub(), FakeWS(), FakeWS()

    async def go():
        await hub.register_customer("c1", "s1", "Ali", cust)
        await hub.add_agent_watcher("c1", agent)
        await hub.take_over("c1", "admin")
        await hub.remove_agent_watcher("c1", agent, "admin")
    run(go())
    actual(cust.sent[-1])
    assert hub.chats["c1"].mode == AI and cust.sent[-1]["reason"] == "agent_disconnected"


@case("TC-HUB-07", M, "Frustration alert is broadcast to every admin", input="alert 'Abusive language'",
      expected="admins receive an 'alert' event with reason and label")
def test_alert(actual):
    hub, admin = LiveHub(), FakeWS()

    async def go():
        await hub.register_customer("c1", "s1", "Ali", FakeWS())
        await hub.add_admin_listener(admin)
        await hub.update_frustration("c1", {"level": 3.4, "label": "abusive", "reasons": ["abusive language"]},
                                     "Abusive language")
    run(go())
    alert = next(e for e in admin.sent if e["type"] == "alert")
    actual(alert["chat"]["alert"])
    assert alert["chat"]["alert"]["reason"] == "Abusive language" and alert["chat"]["alert"]["label"] == "abusive"


@case("TC-HUB-08", M, "admins_online reflects connected admin tabs", expected="False before, True after an admin connects")
def test_admins_online(actual):
    hub = LiveHub()
    before = hub.admins_online()
    run(hub.add_admin_listener(FakeWS()))
    actual(f"before={before}, after={hub.admins_online()}")
    assert not before and hub.admins_online()


@case("TC-HUB-09", M, "Dead admin sockets are dropped instead of crashing broadcasts",
      expected="failing socket removed from listeners")
def test_dead_socket(actual):
    hub, dead = LiveHub(), FakeWS(fail=True)
    hub.admin_listeners.add(dead)
    run(hub.broadcast_admins({"type": "ping"}))
    actual(f"listeners left={len(hub.admin_listeners)}")
    assert dead not in hub.admin_listeners


@case("TC-HUB-10", M, "Customer leaving removes the chat and notifies admins + agents",
      expected="chat removed; admin gets chat_ended; agent gets customer_left")
def test_unregister(actual):
    hub, admin, agent = LiveHub(), FakeWS(), FakeWS()

    async def go():
        await hub.register_customer("c1", "s1", "Ali", FakeWS())
        await hub.add_admin_listener(admin)
        await hub.add_agent_watcher("c1", agent)
        await hub.unregister_customer("c1")
    run(go())
    actual(f"chats={list(hub.chats)}, admin={admin.types()[-1]}, agent={agent.types()[-1]}")
    assert "c1" not in hub.chats and admin.types()[-1] == "chat_ended" and agent.types()[-1] == "customer_left"
