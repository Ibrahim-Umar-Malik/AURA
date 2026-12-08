import uuid
import enum
from datetime import datetime
from sqlalchemy import (
    Boolean, String, Text, Float, Integer, DateTime, ForeignKey, LargeBinary, Enum as SAEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class ConversationStatus(str, enum.Enum):
    ACTIVE = "Active"
    RESOLVED = "Resolved"
    ESCALATED = "Escalated"
    FLAGGED = "Flagged"


class SenderType(str, enum.Enum):
    CUSTOMER = "Customer"
    AURA = "AURA"
    AGENT = "Agent"


class SentimentPolarity(str, enum.Enum):
    POSITIVE = "Positive"
    NEGATIVE = "Negative"
    NEUTRAL = "Neutral"


class Customer(Base):
    __tablename__ = "customer"

    customerID: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    sessionID: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # AURA Wear customer id (store.customers.id) when the shopper was signed in to the store.
    storeCustomerId: Mapped[str | None] = mapped_column(String(36), nullable=True)
    registrationDate: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    conversations: Mapped[list["Conversation"]] = relationship("Conversation", back_populates="customer")


class Conversation(Base):
    __tablename__ = "conversation"

    conversationID: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    customerID: Mapped[str] = mapped_column(String(36), ForeignKey("customer.customerID"))
    startTime: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    endTime: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[ConversationStatus] = mapped_column(SAEnum(ConversationStatus), default=ConversationStatus.ACTIVE)
    # Set when the frustration monitor pages an admin, and when a human takes the chat over.
    alertLevel: Mapped[str | None] = mapped_column(String(20), nullable=True)
    alertReason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    alertAt: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    handledBy: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # "store" (AURA Wear widget) or "portal" (the standalone chat page); demo/test chats are flagged
    # so analytics can show real users only.
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)
    isDemo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Store tools AURA used in this chat, e.g. "order_lookup,product_search,return_created".
    storeActions: Mapped[str | None] = mapped_column(String(300), nullable=True)

    customer: Mapped["Customer"] = relationship("Customer", back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship("Message", back_populates="conversation")


class Message(Base):
    __tablename__ = "message"

    messageID: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    conversationID: Mapped[str] = mapped_column(String(36), ForeignKey("conversation.conversationID"))
    senderType: Mapped[SenderType] = mapped_column(SAEnum(SenderType), nullable=False)
    messageText: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    processedAt: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Voice turns: path (under VOICE_STORAGE_PATH) of the customer's recording or AURA's spoken reply.
    audioPath: Mapped[str | None] = mapped_column(String(500), nullable=True)

    conversation: Mapped["Conversation"] = relationship("Conversation", back_populates="messages")
    intent_record: Mapped["IntentRecord | None"] = relationship("IntentRecord", back_populates="message", uselist=False)
    sentiment_record: Mapped["SentimentRecord | None"] = relationship("SentimentRecord", back_populates="message", uselist=False)


class IntentRecord(Base):
    __tablename__ = "intent_record"

    intentID: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    messageID: Mapped[str] = mapped_column(String(36), ForeignKey("message.messageID"))
    intentLabel: Mapped[str] = mapped_column(String(100), nullable=False)
    confidenceScore: Mapped[float] = mapped_column(Float, nullable=False)
    modelUsed: Mapped[str] = mapped_column(String(100), nullable=False)
    createdAt: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    message: Mapped["Message"] = relationship("Message", back_populates="intent_record")


class SentimentRecord(Base):
    __tablename__ = "sentiment_record"

    sentimentID: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    messageID: Mapped[str] = mapped_column(String(36), ForeignKey("message.messageID"))
    polarity: Mapped[SentimentPolarity] = mapped_column(SAEnum(SentimentPolarity), nullable=False)
    intensityScore: Mapped[float] = mapped_column(Float, nullable=False)
    createdAt: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    message: Mapped["Message"] = relationship("Message", back_populates="sentiment_record")


class KnowledgeBase(Base):
    __tablename__ = "knowledge_base"

    documentID: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    filePath: Mapped[str] = mapped_column(String(500), nullable=False)
    chunkCount: Mapped[int] = mapped_column(Integer, default=0)
    embeddingModel: Mapped[str] = mapped_column(String(100), nullable=False)
    uploadedAt: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Extracted text, so the index can be rebuilt on hosts whose disk is wiped on restart.
    content: Mapped[str | None] = mapped_column(Text, nullable=True)


class VoiceClip(Base):
    """Audio for a voice message or spoken reply when VOICE_STORE=db (ephemeral-disk hosts)."""
    __tablename__ = "voice_clip"

    messageID: Mapped[str] = mapped_column(String(36), primary_key=True)
    mime: Mapped[str] = mapped_column(String(40), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    createdAt: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
