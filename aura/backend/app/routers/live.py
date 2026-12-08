"""Live monitoring + human takeover for the admin portal.

    /ws/admin/live                           chat list snapshot, then chat_started / chat_updated /
                                             chat_ended / alert events
    /ws/agent/{conversation_id}              one chat: history + live messages, and the actions
                                             takeover / message / release / resolve
Both expect {"token": "<admin access token>"} as the first message: tokens in the URL would be
written to the server's access log.
    GET /api/live/chats                      current live chats (same data as the snapshot)
"""
import asyncio
from datetime import datetime

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.auth.deps import require_admin
from app.auth.jwt_handler import decode_token
from app.database import AsyncSessionLocal, enum_text, read_rows
from app.models.conversation import Conversation, ConversationStatus, Message, SenderType
from app.models.user import Admin
from app.services.frustration_service import get_frustration_tracker
from app.services.live_hub import HUMAN, get_hub
from app.services.voice_service import audio_url

router = APIRouter(tags=["Live"])

_SENDER = {SenderType.CUSTOMER: "customer", SenderType.AURA: "aura", SenderType.AGENT: "agent"}


async def _authenticate(websocket: WebSocket) -> str | None:
    """Accept, then read {"token": ...} as the first message. Closes and returns None if invalid."""
    await websocket.accept()
    try:
        first = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        username = await _admin_from_token(first.get("token") if isinstance(first, dict) else None)
    except Exception:
        username = None
    if not username:
        await websocket.close(code=4401, reason="Not signed in")
    return username


async def _admin_from_token(token: str | None) -> str | None:
    """Username for a valid, active admin access token, else None."""
    if not token:
        return None
    try:
        payload = decode_token(token)
    except ValueError:
        return None
    username = payload.get("sub")
    if payload.get("type") != "access" or not username:
        return None
    async with AsyncSessionLocal() as db:
        admin = (await db.execute(select(Admin).where(Admin.username == username))).scalar_one_or_none()
    return username if admin and admin.isActive else None


@router.get("/api/live/chats", dependencies=[Depends(require_admin)])
async def live_chats():
    return [c.summary() for c in get_hub().chats.values()]


@router.websocket("/ws/admin/live")
async def admin_live(websocket: WebSocket):
    username = await _authenticate(websocket)
    if not username:
        return
    hub = get_hub()
    await hub.add_admin_listener(websocket)
    try:
        while True:
            await websocket.receive_text()   # keep-alive pings; nothing to act on
    except WebSocketDisconnect:
        pass
    finally:
        hub.remove_admin_listener(websocket)


async def _history(conversation_id: str) -> list[dict]:
    rows = await read_rows(
        select(enum_text(Message.senderType).label("senderType"), Message.messageText, Message.messageID, Message.timestamp, Message.audioPath)
        .where(Message.conversationID == conversation_id).order_by(Message.timestamp))
    return [{
        "sender": _SENDER.get(SenderType[m["senderType"]], "aura"),
        "text": m["messageText"],
        "messageID": m["messageID"],
        "at": m["timestamp"].isoformat() + "Z",
        "audioUrl": audio_url(m["messageID"]) if m["audioPath"] else None,
    } for m in rows]


async def _log(conversation_id: str, text: str, sender: SenderType = SenderType.AGENT,
               **conversation_updates) -> str:
    """Save a message (and optional conversation field updates); returns the message ID."""
    async with AsyncSessionLocal() as db:
        msg = Message(conversationID=conversation_id, senderType=sender, messageText=text)
        db.add(msg)
        if conversation_updates:
            conv = (await db.execute(
                select(Conversation).where(Conversation.conversationID == conversation_id)
            )).scalar_one_or_none()
            for field, value in (conv and conversation_updates or {}).items():
                setattr(conv, field, value)
        await db.commit()
        return msg.messageID


@router.websocket("/ws/agent/{conversation_id}")
async def websocket_agent(websocket: WebSocket, conversation_id: str):
    username = await _authenticate(websocket)
    if not username:
        return

    hub = get_hub()
    await hub.add_agent_watcher(conversation_id, websocket)
    chat = hub.chats.get(conversation_id)
    await websocket.send_json({
        "type": "init",
        "agent": username,
        "chat": chat.summary() if chat else None,       # None: customer not connected
        "history": await _history(conversation_id),
    })

    async def error(text: str):
        await websocket.send_json({"type": "error", "message": text})

    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action")
            chat = hub.chats.get(conversation_id)

            if action == "takeover":
                if not chat:
                    await error("The customer has left this chat.")
                elif chat.mode == HUMAN and chat.agent != username:
                    await error(f"{chat.agent} is already handling this chat.")
                else:
                    await hub.take_over(conversation_id, username)
                    text = f"[JOINED] {username} took over the chat from AURA."
                    msg_id = await _log(conversation_id, text, handledBy=username,
                                        status=ConversationStatus.ESCALATED)
                    await hub.record_message(conversation_id, "system", text, msg_id)

            elif action == "message":
                text = (data.get("text") or "").strip()
                if not text:
                    continue
                if not chat or chat.mode != HUMAN or chat.agent != username:
                    await error("Take over the chat before messaging the customer.")
                    continue
                msg_id = await _log(conversation_id, text)
                await hub.send_customer(conversation_id, {
                    "type": "agent_message", "text": text, "agent": username, "message_id": msg_id})
                await hub.record_message(conversation_id, "agent", text, msg_id, {"agent": username})

            elif action == "release":
                if chat and chat.mode == HUMAN:
                    await hub.release(conversation_id, username)
                    get_frustration_tracker().reset(conversation_id)   # a human dealt with it
                    text = f"[LEFT] {username} handed the chat back to AURA."
                    msg_id = await _log(conversation_id, text)
                    await hub.record_message(conversation_id, "system", text, msg_id)

            elif action == "resolve":
                if chat and chat.mode == HUMAN:
                    await hub.release(conversation_id, username, reason="resolved")
                await hub.send_customer(conversation_id, {"type": "resolved", "agent": username})
                text = f"[RESOLVED] {username} marked this conversation as resolved."
                msg_id = await _log(conversation_id, text, status=ConversationStatus.RESOLVED,
                                    endTime=datetime.utcnow())
                await hub.record_message(conversation_id, "system", text, msg_id)
                get_frustration_tracker().reset(conversation_id)
    except WebSocketDisconnect:
        pass
    finally:
        chat = hub.chats.get(conversation_id)
        was_handling = bool(chat and chat.mode == HUMAN and chat.agent == username)
        await hub.remove_agent_watcher(conversation_id, websocket, username)
        if was_handling and chat.mode != HUMAN:   # closed the tab mid-takeover: AURA resumes
            text = f"[LEFT] {username} disconnected; AURA resumed the chat."
            msg_id = await _log(conversation_id, text)
            await hub.record_message(conversation_id, "system", text, msg_id)
