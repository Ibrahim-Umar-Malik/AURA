from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.auth.deps import require_admin
from app.database import get_db
from app.models.conversation import Conversation, Message, IntentRecord, SentimentRecord, ConversationStatus
from app.schemas.chat import ConversationResponse, ConversationDetail, MessageResponse, StatusUpdate
from app.services.voice_service import audio_url

router = APIRouter(prefix="/api/conversations", tags=["Conversations"], dependencies=[Depends(require_admin)])


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Conversation).where(Conversation.conversationID == conversation_id)
    )
    conversation = result.scalar_one_or_none()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msg_result = await db.execute(
        select(Message).where(Message.conversationID == conversation_id).order_by(Message.timestamp)
    )
    messages = msg_result.scalars().all()

    message_responses = []
    for msg in messages:
        intent_r = await db.execute(select(IntentRecord).where(IntentRecord.messageID == msg.messageID))
        intent = intent_r.scalar_one_or_none()
        sent_r = await db.execute(select(SentimentRecord).where(SentimentRecord.messageID == msg.messageID))
        sentiment = sent_r.scalar_one_or_none()
        message_responses.append(MessageResponse(
            messageID=msg.messageID,
            senderType=msg.senderType.value,
            messageText=msg.messageText,
            timestamp=msg.timestamp,
            intent=intent.intentLabel if intent else None,
            sentiment=sentiment.polarity.value if sentiment else None,
            confidence=intent.confidenceScore if intent else None,
            audioUrl=audio_url(msg.messageID) if msg.audioPath else None,
        ))

    return ConversationDetail(
        conversationID=conversation.conversationID,
        status=conversation.status,
        startTime=conversation.startTime,
        alertLevel=conversation.alertLevel,
        alertReason=conversation.alertReason,
        handledBy=conversation.handledBy,
        source=conversation.source,
        storeActions=conversation.storeActions,
        messages=message_responses,
    )


@router.get("/summary/list")
async def list_conversations_summary(
    status: str | None = Query(None),
    real_only: bool = False,
    source: str | None = Query(None, pattern="^(store|portal)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Returns conversations with their top intent + latest sentiment for the logs table."""
    query = select(Conversation).order_by(Conversation.startTime.desc())
    if status:
        try:
            status_enum = ConversationStatus(status)
            query = query.where(Conversation.status == status_enum)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    if real_only:
        query = query.where(Conversation.isDemo.is_(False))
    if source:
        query = query.where(Conversation.source == source)
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    convs = result.scalars().all()

    rows = []
    for conv in convs:
        # Top intent (highest confidence)
        intent_r = await db.execute(
            select(IntentRecord)
            .join(Message, IntentRecord.messageID == Message.messageID)
            .where(Message.conversationID == conv.conversationID)
            .order_by(IntentRecord.confidenceScore.desc())
            .limit(1)
        )
        top_intent = intent_r.scalar_one_or_none()

        # Latest sentiment
        sent_r = await db.execute(
            select(SentimentRecord)
            .join(Message, SentimentRecord.messageID == Message.messageID)
            .where(Message.conversationID == conv.conversationID)
            .order_by(Message.timestamp.desc())
            .limit(1)
        )
        latest_sent = sent_r.scalar_one_or_none()

        rows.append({
            "conversationID": conv.conversationID,
            "customerID": conv.customerID,
            "status": conv.status.value,
            "startTime": conv.startTime.isoformat() + "Z",
            "endTime": conv.endTime.isoformat() + "Z" if conv.endTime else None,
            "source": conv.source,
            "isDemo": conv.isDemo,
            "storeActions": conv.storeActions,
            "topIntent": top_intent.intentLabel if top_intent else None,
            "intentConfidence": top_intent.confidenceScore if top_intent else None,
            "sentiment": latest_sent.polarity.value if latest_sent else None,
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
