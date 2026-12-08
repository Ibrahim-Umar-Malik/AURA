"""Live hub: connects customer chats to the admin portal for monitoring and human takeover.

    customers        one WebSocket per open customer chat (/ws/chat/...)
    admin listeners  admin portal tabs subscribed to /ws/admin/live (chat list + alerts)
    agent watchers   admins viewing one chat at /ws/agent/{conversation_id}

A chat is in "ai" mode (AURA answers) or "human" mode (an admin took over; AURA stays silent and
customer messages are relayed to the agent). Everything lives in memory: the backend runs as a
single process, and the durable record (messages, flags) is in the database.
"""
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime

from fastapi import WebSocket

logger = logging.getLogger(__name__)

AI, HUMAN = "ai", "human"


def _now() -> str:
    return datetime.utcnow().isoformat() + "Z"


@dataclass
class LiveChat:
    conversation_id: str
    session_id: str
    customer_name: str
    websocket: WebSocket
    mode: str = AI
    agent: str | None = None
    frustration: dict = field(default_factory=lambda: {"level": 0, "label": "calm", "reasons": []})
    alert: dict | None = None             # {"reason", "label", "at"} once admins were paged
    started_at: str = field(default_factory=_now)
    last_message: dict | None = None
    transcript: deque = field(default_factory=lambda: deque(maxlen=100))

    def summary(self) -> dict:
        return {
            "conversationID": self.conversation_id,
            "customerName": self.customer_name,
            "mode": self.mode,
            "agent": self.agent,
            "frustration": self.frustration,
            "alert": self.alert,
            "startedAt": self.started_at,
            "lastMessage": self.last_message,
        }


class LiveHub:
    def __init__(self):
        self.chats: dict[str, LiveChat] = {}
        self.admin_listeners: set[WebSocket] = set()
        self.agent_watchers: dict[str, set[WebSocket]] = {}

    # ------------------------------------------------------------------ sending
    @staticmethod
    async def _send(ws: WebSocket, event: dict) -> bool:
        try:
            await ws.send_json(event)
            return True
        except Exception:
            return False

    async def _fanout(self, sockets: set[WebSocket], event: dict):
        dead = [ws for ws in list(sockets) if not await self._send(ws, event)]
        for ws in dead:
            sockets.discard(ws)

    async def broadcast_admins(self, event: dict):
        await self._fanout(self.admin_listeners, event)

    async def publish_to_agents(self, conversation_id: str, event: dict):
        await self._fanout(self.agent_watchers.get(conversation_id, set()), event)

    async def send_customer(self, conversation_id: str, event: dict) -> bool:
        chat = self.chats.get(conversation_id)
        return bool(chat) and await self._send(chat.websocket, event)

    async def _chat_updated(self, chat: LiveChat):
        await self.broadcast_admins({"type": "chat_updated", "chat": chat.summary()})

    # ------------------------------------------------------------------ customers
    async def register_customer(self, conversation_id: str, session_id: str, name: str,
                                websocket: WebSocket) -> LiveChat:
        chat = LiveChat(conversation_id, session_id, name or "Guest", websocket)
        self.chats[conversation_id] = chat
        await self.broadcast_admins({"type": "chat_started", "chat": chat.summary()})
        return chat

    async def unregister_customer(self, conversation_id: str):
        chat = self.chats.pop(conversation_id, None)
        if chat:
            await self.broadcast_admins({"type": "chat_ended", "conversationID": conversation_id})
            await self.publish_to_agents(conversation_id, {"type": "customer_left"})

    def is_human_mode(self, conversation_id: str) -> bool:
        chat = self.chats.get(conversation_id)
        return bool(chat and chat.mode == HUMAN)

    def admins_online(self) -> bool:
        return bool(self.admin_listeners) or any(self.agent_watchers.values())

    async def record_message(self, conversation_id: str, sender: str, text: str,
                             message_id: str | None = None, extra: dict | None = None):
        """Add a message to the live transcript and push it to watching agents + the admin list."""
        chat = self.chats.get(conversation_id)
        if not chat:
            return
        message = {"sender": sender, "text": text, "messageID": message_id, "at": _now(), **(extra or {})}
        chat.transcript.append(message)
        chat.last_message = {"sender": sender, "text": text[:140], "at": message["at"]}
        await self.publish_to_agents(conversation_id, {"type": "message", "message": message})
        await self._chat_updated(chat)

    async def update_frustration(self, conversation_id: str, frustration: dict, alert_reason: str | None):
        chat = self.chats.get(conversation_id)
        if not chat:
            return
        chat.frustration = frustration
        if alert_reason:
            chat.alert = {"reason": alert_reason, "label": frustration["label"], "at": _now()}
            await self.broadcast_admins({"type": "alert", "chat": chat.summary()})
        await self.publish_to_agents(conversation_id, {"type": "chat", "chat": chat.summary()})
        await self._chat_updated(chat)

    # ------------------------------------------------------------------ admins / agents
    async def add_admin_listener(self, ws: WebSocket):
        self.admin_listeners.add(ws)
        await self._send(ws, {"type": "snapshot", "chats": [c.summary() for c in self.chats.values()]})

    def remove_admin_listener(self, ws: WebSocket):
        self.admin_listeners.discard(ws)

    async def add_agent_watcher(self, conversation_id: str, ws: WebSocket):
        self.agent_watchers.setdefault(conversation_id, set()).add(ws)

    async def remove_agent_watcher(self, conversation_id: str, ws: WebSocket, agent: str):
        watchers = self.agent_watchers.get(conversation_id, set())
        watchers.discard(ws)
        chat = self.chats.get(conversation_id)
        # The agent who took over closed their tab: don't leave the customer talking to nobody.
        if chat and chat.mode == HUMAN and chat.agent == agent and not watchers:
            await self.release(conversation_id, agent, reason="agent_disconnected")

    async def take_over(self, conversation_id: str, agent: str) -> bool:
        chat = self.chats.get(conversation_id)
        if not chat:
            return False
        chat.mode, chat.agent = HUMAN, agent
        await self.send_customer(conversation_id, {"type": "agent_joined", "agent": agent})
        await self.publish_to_agents(conversation_id, {"type": "chat", "chat": chat.summary()})
        await self._chat_updated(chat)
        return True

    async def release(self, conversation_id: str, agent: str, reason: str = "released"):
        chat = self.chats.get(conversation_id)
        if not chat or chat.mode != HUMAN:
            return
        chat.mode, chat.agent = AI, None
        await self.send_customer(conversation_id, {"type": "agent_left", "agent": agent, "reason": reason})
        await self.publish_to_agents(conversation_id, {"type": "chat", "chat": chat.summary()})
        await self._chat_updated(chat)


_hub: LiveHub | None = None


def get_hub() -> LiveHub:
    global _hub
    if _hub is None:
        _hub = LiveHub()
    return _hub
