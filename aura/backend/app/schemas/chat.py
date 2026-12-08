from pydantic import BaseModel, field_serializer
from datetime import datetime
from app.models.conversation import ConversationStatus


def _utc(dt: datetime | None) -> str | None:
    """DB times are naive UTC; mark them so browsers convert to local time correctly."""
    return dt.isoformat() + "Z" if dt and dt.tzinfo is None else (dt.isoformat() if dt else None)


class ConversationResponse(BaseModel):
    conversationID: str
    customerID: str
    status: ConversationStatus
    startTime: datetime
    endTime: datetime | None = None

    model_config = {"from_attributes": True}

    @field_serializer("startTime", "endTime")
    def _ser(self, v):
        return _utc(v)


class MessageResponse(BaseModel):
    messageID: str
    senderType: str
    messageText: str
    timestamp: datetime
    intent: str | None = None
    sentiment: str | None = None
    confidence: float | None = None
    audioUrl: str | None = None   # set for voice messages and spoken replies

    model_config = {"from_attributes": True}

    @field_serializer("timestamp")
    def _ser(self, v):
        return _utc(v)


class ConversationDetail(BaseModel):
    conversationID: str
    status: ConversationStatus
    startTime: datetime
    alertLevel: str | None = None      # frustration monitor (see services/frustration_service)
    alertReason: str | None = None
    handledBy: str | None = None       # admin who took the chat over from AURA
    source: str | None = None          # "store" (AURA Wear widget) or "portal"
    storeActions: str | None = None    # store tools used in this chat
    messages: list[MessageResponse] = []

    model_config = {"from_attributes": True}

    @field_serializer("startTime")
    def _ser(self, v):
        return _utc(v)


class StatusUpdate(BaseModel):
    status: ConversationStatus
