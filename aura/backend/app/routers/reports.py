"""Reports: PDF analytics report and CSV conversation export (admin dashboard)."""
from datetime import datetime
from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.auth.deps import require_admin
from app.database import get_db
from app.models.conversation import (
    Conversation, IntentRecord, SentimentRecord, ConversationStatus,
)
from app.services.report_service import get_report_generator

router = APIRouter(prefix="/api/reports", tags=["Reports"], dependencies=[Depends(require_admin)])


@router.get("/pdf")
async def generate_pdf_report(
    period: str = Query("monthly", pattern="^(daily|weekly|monthly)$"),
    db: AsyncSession = Depends(get_db),
):
    """Generate and stream a PDF analytics report."""
    try:
        analytics_data = await _build_analytics_dict(db, period)
        conversations = await _build_conversations_list(db)

        gen = get_report_generator()
        pdf_bytes = gen.generate_pdf(analytics_data, conversations, period)

        filename = f"AURA_Report_{period}_{datetime.utcnow().strftime('%Y%m%d')}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ImportError as e:
        raise HTTPException(
            status_code=501,
            detail=f"ReportLab not installed: {e}. Run: pip install reportlab",
        )


@router.get("/csv")
async def export_conversations_csv(
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Export conversations as CSV."""
    conversations = await _build_conversations_list(db, status_filter=status)
    gen = get_report_generator()
    csv_content = gen.generate_csv(conversations)

    filename = f"AURA_Conversations_{datetime.utcnow().strftime('%Y%m%d')}.csv"
    return Response(
        content=csv_content.encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── Helpers ──────────────────────────────────────────────────────────────────

async def _build_analytics_dict(db: AsyncSession, period: str) -> dict:
    from datetime import timedelta

    total_r = await db.execute(select(func.count(Conversation.conversationID)))
    total = total_r.scalar() or 0

    unres_r = await db.execute(
        select(func.count(Conversation.conversationID)).where(
            Conversation.status.in_([ConversationStatus.ACTIVE, ConversationStatus.FLAGGED])
        )
    )
    unresolved = unres_r.scalar() or 0

    flag_r = await db.execute(
        select(func.count(Conversation.conversationID)).where(
            Conversation.status == ConversationStatus.FLAGGED
        )
    )
    flagged = flag_r.scalar() or 0

    resolved_r = await db.execute(
        select(func.count(Conversation.conversationID)).where(
            Conversation.status == ConversationStatus.RESOLVED
        )
    )
    resolved = resolved_r.scalar() or 0
    resolution_rate = round(resolved / total * 100, 1) if total else 0.0

    intent_r = await db.execute(
        select(IntentRecord.intentLabel, func.count(IntentRecord.intentID))
        .group_by(IntentRecord.intentLabel)
        .order_by(func.count(IntentRecord.intentID).desc())
        .limit(10)
    )
    top_intents = [{"label": r[0], "count": r[1]} for r in intent_r.fetchall()]

    sent_r = await db.execute(
        select(SentimentRecord.polarity, func.count(SentimentRecord.sentimentID))
        .group_by(SentimentRecord.polarity)
    )
    dist: dict[str, int] = {}
    for row in sent_r.fetchall():
        key = row[0].value if hasattr(row[0], "value") else str(row[0])
        dist[key] = row[1]
    pos = dist.get("Positive", 0)
    neu = dist.get("Neutral", 0)
    neg = dist.get("Negative", 0)
    total_s = pos + neu + neg
    avg_sent = round((pos * 1.0 + neu * 0.5) / max(total_s, 1), 4)

    # Simple daily trend for last 7 entries
    trend = []
    days_map = {"daily": 1, "weekly": 7, "monthly": 30}
    n_days = min(days_map.get(period, 7), 7)
    for i in range(n_days - 1, -1, -1):
        day = (datetime.utcnow() - timedelta(days=i)).strftime("%Y-%m-%d")
        trend.append({"date": day, "positive": 0, "neutral": 0, "negative": 0})

    return {
        "period": period,
        "totalConversations": total,
        "unresolvedCount": unresolved,
        "flaggedCount": flagged,
        "resolvedCount": resolved,
        "resolutionRate": resolution_rate,
        "avgSentimentScore": avg_sent,
        "sentimentDistribution": {"positive": pos, "neutral": neu, "negative": neg},
        "topIntents": top_intents,
        "sentimentTrend": trend,
        "generatedAt": datetime.utcnow().isoformat(),
    }


async def _build_conversations_list(
    db: AsyncSession,
    status_filter: str | None = None,
) -> list[dict]:
    q = select(Conversation)
    if status_filter:
        try:
            q = q.where(Conversation.status == ConversationStatus(status_filter))
        except ValueError:
            pass
    q = q.order_by(Conversation.startTime.desc()).limit(100)

    result = await db.execute(q)
    convs = result.scalars().all()

    rows = []
    for c in convs:
        rows.append({
            "conversationID": c.conversationID,
            "customerID":     c.customerID,
            "status":         c.status.value if hasattr(c.status, "value") else str(c.status),
            "startTime":      c.startTime.isoformat() if c.startTime else "",
            "endTime":        c.endTime.isoformat() if c.endTime else "",
            "topIntent":      "—",
            "sentiment":      "—",
            "messageCount":   0,
        })
    return rows
