from pydantic import BaseModel
from datetime import datetime


class IntentCount(BaseModel):
    label: str
    count: int


class SentimentTrend(BaseModel):
    date: str
    positive: int
    negative: int
    neutral: int


class AnalyticsSummary(BaseModel):
    period: str
    totalConversations: int
    unresolvedCount: int
    flaggedCount: int
    avgSentimentScore: float
    topIntents: list[IntentCount]
    sentimentTrend: list[SentimentTrend]
    resolutionRate: float = 0.0


class KnowledgeBaseResponse(BaseModel):
    documentID: str
    title: str
    category: str
    chunkCount: int
    embeddingModel: str
    uploadedAt: datetime

    model_config = {"from_attributes": True}
