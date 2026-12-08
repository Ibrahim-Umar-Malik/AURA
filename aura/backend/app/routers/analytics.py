"""Dashboard analytics: totals, top intents, sentiment trend, resolution rate (cached briefly).

real_only=true excludes demo/test conversations (Conversation.isDemo) so the numbers reflect real users.
"""
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.auth.deps import require_admin
from app.database import get_db
from app.models.conversation import (
    Conversation, Message, IntentRecord, SentimentRecord,
    ConversationStatus,
)
from app.schemas.analytics import AnalyticsSummary, IntentCount, SentimentTrend
from app.services.cache_service import get_cache

router = APIRouter(prefix="/api/analytics", tags=["Analytics"], dependencies=[Depends(require_admin)])

_PERIOD_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}

# Older records stored labels with spaces ("general inquiry"); count them with the underscore form.
_LABEL = func.replace(IntentRecord.intentLabel, " ", "_")


def _conv_filter(real_only: bool):
    return [Conversation.isDemo.is_(False)] if real_only else []


async def _count(db: AsyncSession, *where) -> int:
    return (await db.execute(select(func.count(Conversation.conversationID)).where(*where))).scalar() or 0


@router.get("/", response_model=AnalyticsSummary)
async def get_analytics(
    period: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    real_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    cache = get_cache()
    cache_key = f"analytics:{period}:{real_only}"
    cached = cache.get(cache_key)
    if cached:
        return AnalyticsSummary(**cached)

    days = _PERIOD_DAYS.get(period, 1)
    cf = _conv_filter(real_only)

    total = await _count(db, *cf)
    unresolved = await _count(db, Conversation.status.in_([ConversationStatus.ACTIVE, ConversationStatus.FLAGGED]), *cf)
    flagged = await _count(db, Conversation.status == ConversationStatus.FLAGGED, *cf)

    intent_r = await db.execute(
        select(_LABEL, func.count(IntentRecord.intentID))
        .join(Message, Message.messageID == IntentRecord.messageID)
        .join(Conversation, Conversation.conversationID == Message.conversationID)
        .where(*cf).group_by(_LABEL).order_by(func.count(IntentRecord.intentID).desc()).limit(10)
    )
    top_intents = [IntentCount(label=r[0], count=r[1]) for r in intent_r.fetchall()]

    # Avg sentiment score (Positive=1, Neutral=0.5, Negative=0)
    sent_dist = await _sentiment_counts(db, cf)
    pos, neu, neg = (sent_dist.get(k, 0) for k in ("Positive", "Neutral", "Negative"))
    avg_sentiment = round((pos * 1.0 + neu * 0.5) / max(pos + neu + neg, 1), 4)

    summary = AnalyticsSummary(
        period=period,
        totalConversations=total,
        unresolvedCount=unresolved,
        flaggedCount=flagged,
        avgSentimentScore=avg_sentiment,
        topIntents=top_intents,
        sentimentTrend=await _build_sentiment_trend(db, days, cf),
    )
    cache.set(cache_key, summary.model_dump(), ttl=60)
    return summary


@router.get("/detail")
async def get_analytics_detail(
    period: str = Query("weekly", pattern="^(daily|weekly|monthly)$"),
    real_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    """Extended analytics: resolution rate, escalations, message volume, chats by source."""
    cache = get_cache()
    cache_key = f"analytics_detail:{period}:{real_only}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    cf = _conv_filter(real_only)
    total = await _count(db, *cf)
    resolved = await _count(db, Conversation.status == ConversationStatus.RESOLVED, *cf)
    escalated = await _count(db, Conversation.status == ConversationStatus.ESCALATED, *cf)
    store_chats = await _count(db, Conversation.source == "store", *cf)

    total_messages = (await db.execute(
        select(func.count(Message.messageID)).join(Conversation).where(*cf))).scalar() or 0

    # Intent accuracy proxy (high-confidence records / total)
    intent_base = (select(func.count(IntentRecord.intentID))
                   .join(Message, Message.messageID == IntentRecord.messageID).join(Conversation).where(*cf))
    total_intent = (await db.execute(intent_base)).scalar() or 0
    high_conf = (await db.execute(intent_base.where(IntentRecord.confidenceScore >= 0.65))).scalar() or 0

    detail = {
        "period": period,
        "realOnly": real_only,
        "totalConversations": total,
        "resolvedCount": resolved,
        "escalatedCount": escalated,
        "storeChats": store_chats,
        "resolutionRate": round(resolved / total * 100, 1) if total else 0.0,
        "totalMessages": total_messages,
        "intentHighConfidenceRate": round(high_conf / total_intent * 100, 1) if total_intent else 0.0,
        "generatedAt": datetime.utcnow().isoformat() + "Z",
    }
    cache.set(cache_key, detail, ttl=60)
    return detail


# ── Helpers ──────────────────────────────────────────────────────────────────

async def _sentiment_counts(db: AsyncSession, cf, since: datetime | None = None, until: datetime | None = None) -> dict:
    q = (select(SentimentRecord.polarity, func.count(SentimentRecord.sentimentID))
         .join(Message, Message.messageID == SentimentRecord.messageID).join(Conversation).where(*cf))
    if since:
        q = q.where(SentimentRecord.createdAt >= since, SentimentRecord.createdAt < until)
    rows = (await db.execute(q.group_by(SentimentRecord.polarity))).fetchall()
    return {(r[0].value if hasattr(r[0], "value") else str(r[0])): r[1] for r in rows}


async def _build_sentiment_trend(db: AsyncSession, days: int, cf) -> list[SentimentTrend]:
    """Per-day sentiment distribution for the last `days` days."""
    trend = []
    for i in range(days - 1, -1, -1):
        day_start = (datetime.utcnow() - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
        dist = await _sentiment_counts(db, cf, day_start, day_start + timedelta(days=1))
        trend.append(SentimentTrend(
            date=day_start.strftime("%Y-%m-%d"),
            positive=dist.get("Positive", 0),
            neutral=dist.get("Neutral", 0),
            negative=dist.get("Negative", 0),
        ))
    return trend
