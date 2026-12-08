"""Dashboard analytics: totals, top intents, sentiment trend, resolution rate (cached briefly).

real_only=true excludes demo/test conversations (Conversation.isDemo) so the numbers reflect real users.
"""
import asyncio
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, select, func
from app.auth.deps import require_admin
from app.database import enum_text, read_rows
from app.models.conversation import (
    Conversation, Message, IntentRecord, SentimentRecord,
    ConversationStatus, SentimentPolarity,
)
from app.schemas.analytics import AnalyticsSummary, IntentCount, SentimentTrend
from app.services.cache_service import get_cache

router = APIRouter(prefix="/api/analytics", tags=["Analytics"], dependencies=[Depends(require_admin)])

_PERIOD_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}

# Older records stored labels with spaces ("general inquiry"); count them with the underscore form.
_LABEL = func.replace(IntentRecord.intentLabel, " ", "_")

# The database may be a long way off (~0.5 s per round trip), so each endpoint runs a handful of
# aggregate queries in parallel instead of one query per number or per day.


_STATUS = enum_text(Conversation.status)          # stored names: ACTIVE, RESOLVED, ...
_POLARITY = enum_text(SentimentRecord.polarity)   # POSITIVE, NEUTRAL, NEGATIVE


def _conv_filter(real_only: bool):
    return [Conversation.isDemo.is_(False)] if real_only else []


def _when(cond):
    return func.coalesce(func.sum(case((cond, 1), else_=0)), 0)


async def _conv_counts(cf) -> dict:
    rows = await read_rows(select(
        func.count(Conversation.conversationID).label("total"),
        _when(_STATUS.in_(["ACTIVE", "FLAGGED"])).label("unresolved"),
        _when(_STATUS == "FLAGGED").label("flagged"),
        _when(_STATUS == "RESOLVED").label("resolved"),
        _when(_STATUS == "ESCALATED").label("escalated"),
        _when(Conversation.source == "store").label("store"),
    ).where(*cf))
    return {k: int(v or 0) for k, v in rows[0].items()}


def _polarity(name) -> str:
    """Stored enum name (POSITIVE) -> label (Positive)."""
    return SentimentPolarity[name].value if name in SentimentPolarity.__members__ else str(name)


@router.get("/", response_model=AnalyticsSummary)
async def get_analytics(
    period: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    real_only: bool = False,
):
    cache = get_cache()
    cache_key = f"analytics:{period}:{real_only}"
    cached = cache.get(cache_key)
    if cached:
        return AnalyticsSummary(**cached)

    days = _PERIOD_DAYS.get(period, 1)
    cf = _conv_filter(real_only)
    first_day = (datetime.utcnow() - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    sentiment = (select(_POLARITY.label("polarity"), func.count(SentimentRecord.sentimentID).label("n"))
                 .join(Message, Message.messageID == SentimentRecord.messageID).join(Conversation).where(*cf))
    day = func.date(SentimentRecord.createdAt)

    by_polarity = _POLARITY
    counts, intents, sent_all, sent_days = await asyncio.gather(
        _conv_counts(cf),
        read_rows(
            select(_LABEL.label("label"), func.count(IntentRecord.intentID).label("n"))
            .join(Message, Message.messageID == IntentRecord.messageID)
            .join(Conversation, Conversation.conversationID == Message.conversationID)
            .where(*cf).group_by(_LABEL).order_by(func.count(IntentRecord.intentID).desc()).limit(10)),
        read_rows(sentiment.group_by(by_polarity)),
        read_rows(sentiment.add_columns(day.label("day")).where(SentimentRecord.createdAt >= first_day)
                  .group_by(day, by_polarity)),
    )

    # Avg sentiment score (Positive=1, Neutral=0.5, Negative=0)
    dist = {_polarity(r["polarity"]): r["n"] for r in sent_all}
    pos, neu, neg = (dist.get(k, 0) for k in ("Positive", "Neutral", "Negative"))
    avg_sentiment = round((pos * 1.0 + neu * 0.5) / max(pos + neu + neg, 1), 4)

    per_day: dict[str, dict] = {}
    for r in sent_days:
        per_day.setdefault(str(r["day"])[:10], {})[_polarity(r["polarity"])] = r["n"]
    trend = []
    for i in range(days):
        date = (first_day + timedelta(days=i)).strftime("%Y-%m-%d")
        d = per_day.get(date, {})
        trend.append(SentimentTrend(date=date, positive=d.get("Positive", 0),
                                    neutral=d.get("Neutral", 0), negative=d.get("Negative", 0)))

    summary = AnalyticsSummary(
        period=period,
        totalConversations=counts["total"],
        unresolvedCount=counts["unresolved"],
        flaggedCount=counts["flagged"],
        avgSentimentScore=avg_sentiment,
        topIntents=[IntentCount(label=r["label"], count=r["n"]) for r in intents],
        sentimentTrend=trend,
    )
    cache.set(cache_key, summary.model_dump(), ttl=30)
    return summary


@router.get("/detail")
async def get_analytics_detail(
    period: str = Query("weekly", pattern="^(daily|weekly|monthly)$"),
    real_only: bool = False,
):
    """Extended analytics: resolution rate, escalations, message volume, chats by source."""
    cache = get_cache()
    cache_key = f"analytics_detail:{period}:{real_only}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    cf = _conv_filter(real_only)
    counts, messages, intents = await asyncio.gather(
        _conv_counts(cf),
        read_rows(select(func.count(Message.messageID).label("n")).join(Conversation).where(*cf)),
        # Intent accuracy proxy (high-confidence records / total)
        read_rows(select(func.count(IntentRecord.intentID).label("total"),
                         _when(IntentRecord.confidenceScore >= 0.65).label("high"))
                  .join(Message, Message.messageID == IntentRecord.messageID).join(Conversation).where(*cf)),
    )
    total, resolved = counts["total"], counts["resolved"]
    total_intent, high_conf = int(intents[0]["total"] or 0), int(intents[0]["high"] or 0)

    detail = {
        "period": period,
        "realOnly": real_only,
        "totalConversations": total,
        "resolvedCount": resolved,
        "escalatedCount": counts["escalated"],
        "storeChats": counts["store"],
        "resolutionRate": round(resolved / total * 100, 1) if total else 0.0,
        "totalMessages": int(messages[0]["n"] or 0),
        "intentHighConfidenceRate": round(high_conf / total_intent * 100, 1) if total_intent else 0.0,
        "generatedAt": datetime.utcnow().isoformat() + "Z",
    }
    cache.set(cache_key, detail, ttl=30)
    return detail
