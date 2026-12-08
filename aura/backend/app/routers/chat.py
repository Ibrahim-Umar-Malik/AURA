import asyncio
import base64
import binascii
import json
import logging
import threading
import uuid
from datetime import datetime
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from sqlalchemy import select
from app.config import settings
from app.database import AsyncSessionLocal
from app.services import voice_service
from app.services.frustration_service import get_frustration_tracker
from app.services.live_hub import get_hub
from app.models.conversation import (
    Customer, Conversation, Message, SenderType, ConversationStatus,
    IntentRecord, SentimentRecord, SentimentPolarity,
)

router = APIRouter(tags=["Chat"])
logger = logging.getLogger(__name__)

# AI pipeline, loaded lazily on first use (or at startup with AURA_PRELOAD_PIPELINE=1)
_NOT_LOADED = object()  # sentinel: distinguishes "not yet tried" from "tried and failed"
_pipeline = _NOT_LOADED
_failed_at = 0.0
_RETRY_AFTER_S = 60      # a failed load (e.g. network blip) is retried instead of breaking AURA until restart
# Concurrent sockets (e.g. React dev double-mount) would otherwise import transformers from two
# threads at once, hit a half-initialised module, and cache the failure as "no pipeline".
_pipeline_lock = threading.Lock()


def _get_pipeline():
    with _pipeline_lock:
        return _load_pipeline_locked()


def _load_pipeline_locked():
    global _pipeline, _failed_at
    import time
    if _pipeline is None and time.time() - _failed_at > _RETRY_AFTER_S:
        _pipeline = _NOT_LOADED
    if _pipeline is _NOT_LOADED:
        try:
            from app.services.pipeline import AURAPipeline
            p = AURAPipeline()
            p.load_models()
            _pipeline = p
        except Exception as e:
            logger.error(f"AI pipeline failed to load (retrying in {_RETRY_AFTER_S}s): {e}")
            _pipeline = None
            _failed_at = time.time()
    return _pipeline


async def _transcribe_voice_turn(websocket: WebSocket, data: dict):
    """Decode + transcribe a voice turn. Returns (transcript, audio_bytes, ext), or None after
    telling the client what went wrong."""
    async def fail(text: str):
        await websocket.send_json({"type": "voice_error", "message": text})

    try:
        audio = base64.b64decode(data.get("audio") or "", validate=True)
    except (binascii.Error, ValueError):
        audio = b""
    if not audio:
        await fail("That recording was empty. Please try again.")
        return None
    if len(audio) > settings.VOICE_MAX_BYTES:
        await fail("That recording is too long. Please keep voice messages under a few minutes.")
        return None
    mime = data.get("mime") or "audio/webm"
    try:
        transcript, _language = await voice_service.transcribe(audio, mime)
    except voice_service.VoiceError as e:
        await fail(str(e))
        return None
    if not transcript:
        await fail("I couldn't hear anything in that recording. Please try again.")
        return None
    return transcript, audio, voice_service.extension_for(mime)


def _store_identity(token: str | None) -> dict | None:
    """Verify the AURA Wear widget token. Returns {"customer_id", "cart_id", "name"} or None.
    customer_id is set only for signed-in shoppers; it is the only key used for order lookups."""
    if not token or not settings.AURA_LINK_SECRET:
        return None
    try:
        claims = jwt.decode(token, settings.AURA_LINK_SECRET, algorithms=["HS256"],
                            audience="aura", issuer="aura-wear-store")
    except JWTError:
        return None
    return {"customer_id": claims.get("sub"), "cart_id": claims.get("cart"), "name": claims.get("name")}


def _add_tools(conversation: Conversation, tools: list[str]) -> None:
    used = set(filter(None, (conversation.storeActions or "").split(",")))
    conversation.storeActions = ",".join(sorted(used | set(tools)))[:300] or None


async def _cart_nudge(websocket: WebSocket, db, conversation: Conversation, identity: dict, hub) -> None:
    """Remind a returning shopper about a bag they left behind (once per day per cart)."""
    from app.services import store_service
    try:
        found = await store_service.abandoned_cart(identity.get("customer_id"), identity.get("cart_id"))
    except Exception as e:
        logger.warning(f"cart nudge skipped: {e}")
        return
    if not found:
        return
    cart_id, lines = found
    first = (identity.get("name") or "").split(" ")[0]
    text = (f"Welcome back{', ' + first if first else ''}! You left {len(lines)} item{'s' if len(lines) != 1 else ''} "
            "in your bag. They're still waiting for you, and I can help with sizes or delivery if you need anything.")
    msg_id = str(uuid.uuid4())
    db.add(Message(messageID=msg_id, conversationID=conversation.conversationID, senderType=SenderType.AURA, messageText=text))
    _add_tools(conversation, ["cart_nudge"])
    await db.commit()
    await store_service.mark_reminded(cart_id)
    await websocket.send_json({"type": "greeting", "message": text, "message_id": msg_id,
                               "cards": [store_service.cart_card(lines)]})
    await hub.record_message(conversation.conversationID, "aura", text, msg_id)


async def _return_action(websocket: WebSocket, db, conversation: Conversation, identity: dict | None, data: dict, hub) -> None:
    """The customer confirmed a return from a button in the widget."""
    from app.services import store_service
    label = f"Return request: {data.get('order_number')} item {data.get('item_id')} ({data.get('reason')}, {data.get('method')})"
    db.add(Message(conversationID=conversation.conversationID, senderType=SenderType.CUSTOMER, messageText=label))
    if not identity or not identity.get("customer_id"):
        reply = "Please sign in to your AURA Wear account to start a return."
    else:
        try:
            r = await store_service.create_return(identity["customer_id"], str(data.get("order_number", "")),
                                                  int(data.get("item_id", 0)), str(data.get("reason", "")),
                                                  str(data.get("method", "pickup")))
            how = ("A courier pickup will be scheduled within 1-2 business days; keep the item in its original "
                   "packaging with tags." if r["method"] == "pickup" else
                   "Drop the parcel at any courier drop-off centre with your Return ID.")
            reply = (f"Done! Your return for **{r['item']}** from {r['orderNumber']} is requested. Your Return ID is "
                     f"**{r['returnNumber']}**. {how} Once it passes inspection, your refund is processed in 5-7 business days.")
            _add_tools(conversation, ["return_created"])
        except (ValueError, TypeError) as e:
            reply = str(e) if isinstance(e, ValueError) else "Something about that return request wasn't right. Please try again."
    msg_id = str(uuid.uuid4())
    db.add(Message(messageID=msg_id, conversationID=conversation.conversationID, senderType=SenderType.AURA, messageText=reply))
    await db.commit()
    await websocket.send_json({"type": "action_result", "message": reply, "message_id": msg_id})
    await hub.record_message(conversation.conversationID, "customer", label)
    await hub.record_message(conversation.conversationID, "aura", reply, msg_id)


@router.websocket("/ws/chat/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    await websocket.accept()
    loop = asyncio.get_event_loop()
    pipeline = await loop.run_in_executor(None, _get_pipeline)

    async with AsyncSessionLocal() as db:
        # Get or create customer
        customer_name = (websocket.query_params.get("name") or "").strip()[:100] or None
        result = await db.execute(select(Customer).where(Customer.sessionID == session_id))
        customer = result.scalar_one_or_none()
        if not customer:
            customer = Customer(sessionID=session_id, name=customer_name)
            db.add(customer)
            await db.commit()
        elif customer_name and customer.name != customer_name:
            customer.name = customer_name
            await db.commit()
            await db.refresh(customer)

        identity = _store_identity(websocket.query_params.get("token"))
        from_store = websocket.query_params.get("source") == "store"
        if identity and identity.get("customer_id") and customer.storeCustomerId != identity["customer_id"]:
            customer.storeCustomerId = identity["customer_id"]
            await db.commit()

        # Chats by seeded demo customers (testing) are flagged so "real users only" analytics exclude them.
        is_demo = False
        if identity and identity.get("customer_id"):
            from app.services import store_service
            try:
                who = await store_service.customer(identity["customer_id"])
                is_demo = bool(who and who.get("is_demo"))
            except Exception:
                pass
        conversation = Conversation(customerID=customer.customerID, source="store" if from_store else "portal",
                                    isDemo=is_demo)
        db.add(conversation)
        await db.commit()
        await db.refresh(conversation)
        # Live store answers only for the store widget (a guest gets sign-in guidance for order questions).
        store_ref = ({"customer_id": (identity or {}).get("customer_id"), "cart_id": (identity or {}).get("cart_id")}
                     if from_store else None)

        # Live hub: admins see this chat, can be alerted about it, and can take it over.
        hub = get_hub()
        await hub.register_customer(conversation.conversationID, session_id,
                                    customer.name or customer_name or "Guest", websocket)
        if from_store and identity:
            await _cart_nudge(websocket, db, conversation, identity, hub)

        try:
            while True:
                raw = await websocket.receive_text()
                data = json.loads(raw)
                if data.get("type") == "ping":      # keep-alive from the widget (tunnels drop idle sockets)
                    continue
                if data.get("type") == "action":
                    if data.get("action") == "return_item":
                        await _return_action(websocket, db, conversation, identity, data, hub)
                    continue
                # Voice turns: {"type": "voice", "audio": <base64>, "mime": ..., "reply_mode": "text"|"voice"}
                voice_turn = data.get("type") == "voice"
                speak_reply = voice_turn and data.get("reply_mode") == "voice"

                msg_id = str(uuid.uuid4())
                user_audio_path = None
                if voice_turn:
                    voice_input = await _transcribe_voice_turn(websocket, data)
                    if voice_input is None:
                        continue
                    user_message, audio, ext = voice_input
                    user_audio_path = await voice_service.store_audio(
                        conversation.conversationID, msg_id, audio, ext)
                else:
                    user_message = data.get("message", "")

                if voice_turn:
                    await websocket.send_json({
                        "type": "transcript",
                        "message_id": msg_id,
                        "text": user_message,
                        "audio_url": voice_service.audio_url(msg_id),
                    })
                # Show it to watching admins straight away, before the (possibly distant) database write.
                await hub.record_message(
                    conversation.conversationID, "customer", user_message, msg_id,
                    {"audioUrl": voice_service.audio_url(msg_id) if user_audio_path else None})

                # Store customer message (messageID is set here, so no refresh round trip is needed)
                msg = Message(
                    messageID=msg_id,
                    conversationID=conversation.conversationID,
                    senderType=SenderType.CUSTOMER,
                    messageText=user_message,
                    audioPath=user_audio_path,
                )
                db.add(msg)
                await db.commit()

                # A human agent has taken over: AURA stays silent, the agent replies.
                if hub.is_human_mode(conversation.conversationID):
                    continue

                bot_id = str(uuid.uuid4())
                if pipeline:
                    result_payload = await pipeline.process(
                        message=user_message,
                        session_id=session_id,
                        conversation_id=conversation.conversationID,
                        admins_online=hub.admins_online(),
                        store=store_ref,
                    )
                    bot_text = result_payload.get("message", "") if isinstance(result_payload, dict) else ""
                else:
                    # Models failed to load. Store questions (orders, stock, bag, returns) don't need
                    # them, so answer those straight from the database; otherwise say so honestly.
                    store_ctx = None
                    if store_ref is not None:
                        from app.services import store_tools
                        store_ctx = await store_tools.gather(user_message, store_ref.get("customer_id"),
                                                             store_ref.get("cart_id"))
                    if store_ctx and store_ctx.reply:
                        bot_text = store_ctx.reply
                        result_payload = {"type": "ai_response", "message": bot_text, "simulated": True,
                                          "cards": store_ctx.cards, "actions": store_ctx.actions, "tools": store_ctx.tools}
                    else:
                        bot_text = ("Sorry, I'm having trouble starting up right now. Please try again in a "
                                    "few minutes, or use the Help page to contact our team.")
                        result_payload = {"type": "ai_response", "message": bot_text, "simulated": True}

                speak = speak_reply and bool(bot_text) and voice_service.enabled()
                if isinstance(result_payload, dict):
                    result_payload["message_id"] = bot_id
                    result_payload["audio_pending"] = speak  # spoken reply follows as an "audio" event
                await websocket.send_json(result_payload)
                if bot_text:      # live view first; the database write follows
                    await hub.record_message(conversation.conversationID, "aura", bot_text, bot_id)

                if pipeline and isinstance(result_payload, dict):
                    # Persist intent record linked to the customer message
                    intent_label = result_payload.get("intent")
                    confidence = result_payload.get("confidence")
                    if intent_label and confidence is not None:
                        db.add(IntentRecord(
                            messageID=msg.messageID,
                            intentLabel=intent_label,
                            confidenceScore=float(confidence),
                            modelUsed="facebook/bart-large-mnli",
                        ))

                    # Persist sentiment record linked to the customer message
                    sentiment_str = result_payload.get("sentiment")
                    intensity = result_payload.get("intensity")
                    if sentiment_str:
                        try:
                            polarity = SentimentPolarity(sentiment_str)
                            db.add(SentimentRecord(
                                messageID=msg.messageID,
                                polarity=polarity,
                                intensityScore=float(intensity) if intensity is not None else 0.5,
                            ))
                        except ValueError:
                            pass

                if isinstance(result_payload, dict) and result_payload.get("tools"):
                    _add_tools(conversation, result_payload["tools"])

                # Persist bot response so it appears in conversation history
                bot_msg = None
                if bot_text:
                    bot_msg = Message(
                        messageID=bot_id,
                        conversationID=conversation.conversationID,
                        senderType=SenderType.AURA,
                        messageText=bot_text,
                    )
                    db.add(bot_msg)
                await db.commit()

                # Frustration monitor → flag the conversation and page the admins
                frustration = result_payload.get("frustration") if isinstance(result_payload, dict) else None
                alert = result_payload.get("alert") if isinstance(result_payload, dict) else None
                if alert:
                    conversation.status = (ConversationStatus.ESCALATED
                                           if "human" in alert.lower() else ConversationStatus.FLAGGED)
                    conversation.alertLevel = (frustration or {}).get("label")
                    conversation.alertReason = alert
                    conversation.alertAt = datetime.utcnow()
                    await db.commit()
                if frustration:
                    await hub.update_frustration(conversation.conversationID, frustration, alert)

                # Speech-to-Speech: speak the reply after the text is already on screen
                if speak and bot_msg:
                    try:
                        speech = await voice_service.synthesize(bot_text)
                        bot_msg.audioPath = await voice_service.store_audio(
                            conversation.conversationID, bot_id, speech, "mp3")
                        await db.commit()
                        await websocket.send_json({
                            "type": "audio",
                            "message_id": bot_id,
                            "audio_url": voice_service.audio_url(bot_id),
                        })
                    except voice_service.VoiceError as e:
                        await websocket.send_json({"type": "audio_error", "message_id": bot_id, "message": str(e)})

        except WebSocketDisconnect:
            # Flagged/escalated chats keep their status so admins can follow up afterwards.
            if conversation.status == ConversationStatus.ACTIVE:
                conversation.status = ConversationStatus.RESOLVED
            conversation.endTime = datetime.utcnow()
            await db.commit()
        finally:
            await hub.unregister_customer(conversation.conversationID)
            get_frustration_tracker().reset(conversation.conversationID)
