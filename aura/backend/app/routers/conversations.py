import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.auth.deps import require_admin
from app.database import enum_text, get_db, read_rows
from app.models.conversation import (Conversation, Message, IntentRecord, SentimentRecord, ConversationStatus,
                                     SenderType, SentimentPolarity)
from app.schemas.chat import ConversationResponse, ConversationDetail, MessageResponse, StatusUpdate
from app.services.voice_service import audio_url

router = APIRouter(prefix="/api/conversations", tags=["Conversations"], dependencies=[Depends(require_admin)])


# Enums are read as their stored names (text): no Postgres enum-type lookups on pooled connections.
_CONV_COLS = (Conversation.conversationID, Conversation.customerID, enum_text(Conversation.status).label("status"),
              Conversation.startTime,
              Conversation.endTime, Conversation.source, Conversation.isDemo, Conversation.storeActions,
              Conversation.alertLevel, Conversation.alertReason, Conversation.handledBy)


def _intents_for(conversation_ids):
    return read_rows(
        select(Message.conversationID.label("cid"), IntentRecord.messageID.label("mid"),
               IntentRecord.intentLabel.label("label"), IntentRecord.confidenceScore.label("conf"))
        .join(Message, IntentRecord.messageID == Message.messageID)
        .where(Message.conversationID.in_(conversation_ids)))


def _sentiments_for(conversation_ids):
    return read_rows(
        select(Message.conversationID.label("cid"), SentimentRecord.messageID.label("mid"),
               enum_text(SentimentRecord.polarity).label("polarity"), Message.timestamp.label("at"))
        .join(Message, SentimentRecord.messageID == Message.messageID)
        .where(Message.conversationID.in_(conversation_ids)))


def _val(name, enum=ConversationStatus):
    """Stored enum name ('RESOLVED') -> its value ('Resolved')."""
    return enum[name].value if name in enum.__members__ else name


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: str):
    # Four reads in parallel: the database can be ~0.5 s away, so no per-message queries.
    conv_rows, messages, intents, sentiments = await asyncio.gather(
        read_rows(select(*_CONV_COLS).where(Conversation.conversationID == conversation_id)),
        read_rows(select(Message.messageID, enum_text(Message.senderType).label("senderType"),
                         Message.messageText, Message.timestamp,
                         Message.audioPath)
                  .where(Message.conversationID == conversation_id).order_by(Message.timestamp)),
        _intents_for([conversation_id]),
        _sentiments_for([conversation_id]),
    )
    if not conv_rows:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conversation = conv_rows[0]
    intent_by_msg = {r["mid"]: r for r in intents}
    sentiment_by_msg = {r["mid"]: r for r in sentiments}

    message_responses = []
    for msg in messages:
        intent = intent_by_msg.get(msg["messageID"])
        sentiment = sentiment_by_msg.get(msg["messageID"])
        message_responses.append(MessageResponse(
            messageID=msg["messageID"],
            senderType=_val(msg["senderType"], SenderType),
            messageText=msg["messageText"],
            timestamp=msg["timestamp"],
            intent=intent["label"] if intent else None,
            sentiment=_val(sentiment["polarity"], SentimentPolarity) if sentiment else None,
            confidence=intent["conf"] if intent else None,
            audioUrl=audio_url(msg["messageID"]) if msg["audioPath"] else None,
        ))

    return ConversationDetail(
        conversationID=conversation["conversationID"],
        status=ConversationStatus[conversation["status"]],
        startTime=conversation["startTime"],
        alertLevel=conversation["alertLevel"],
        alertReason=conversation["alertReason"],
        handledBy=conversation["handledBy"],
        source=conversation["source"],
        storeActions=conversation["storeActions"],
        messages=message_responses,
    )


@router.get("/summary/list")
async def list_conversations_summary(
    status: str | None = Query(None),
    real_only: bool = False,
    source: str | None = Query(None, pattern="^(store|portal)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """Returns conversations with their top intent + latest sentiment for the logs table."""
    query = select(*_CONV_COLS).order_by(Conversation.startTime.desc())
    if status:
        try:
            status_enum = ConversationStatus(status)
            query = query.where(enum_text(Conversation.status) == status_enum.name)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    if real_only:
        query = query.where(Conversation.isDemo.is_(False))
    if source:
        query = query.where(Conversation.source == source)
    convs = await read_rows(query.offset((page - 1) * page_size).limit(page_size))
    ids = [c["conversationID"] for c in convs]
    intents, sentiments = await asyncio.gather(_intents_for(ids), _sentiments_for(ids)) if ids else ([], [])

    top_intent: dict[str, dict] = {}       # highest confidence per conversation
    for r in intents:
        best = top_intent.get(r["cid"])
        if best is None or (r["conf"] or 0) > (best["conf"] or 0):
            top_intent[r["cid"]] = r
    latest_sent: dict[str, dict] = {}      # most recent message's sentiment per conversation
    for r in sentiments:
        cur = latest_sent.get(r["cid"])
        if cur is None or r["at"] > cur["at"]:
            latest_sent[r["cid"]] = r

    rows = []
    for conv in convs:
        cid = conv["conversationID"]
        ti, ls = top_intent.get(cid), latest_sent.get(cid)
        rows.append({
            "conversationID": cid,
            "customerID": conv["customerID"],
            "status": _val(conv["status"]),
            "startTime": conv["startTime"].isoformat() + "Z",
            "endTime": conv["endTime"].isoformat() + "Z" if conv["endTime"] else None,
            "source": conv["source"],
            "isDemo": conv["isDemo"],
            "storeActions": conv["storeActions"],
            "topIntent": ti["label"] if ti else None,
            "intentConfidence": ti["conf"] if ti else None,
            "sentiment": _val(ls["polarity"], SentimentPolarity) if ls else None,
        })
    return rows


@router.patch("/{conversation_id}", response_model=ConversationResponse)
async def update_conversation_status(
    conversation_id: str,
    update: StatusUpdate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Conversation).where(Conversation.conversationID == conversation_id)
    )
    conversation = result.scalar_one_or_none()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conversation.status = update.status
    await db.commit()
    await db.refresh(conversation)
    return conversation
