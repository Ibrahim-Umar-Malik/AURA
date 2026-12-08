"""Report generation — PDF (ReportLab) + CSV export."""
import csv
import io
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generates analytics PDF reports and CSV exports."""

    # ------------------------------------------------------------------
    # PDF
    # ------------------------------------------------------------------
    def generate_pdf(
        self,
        analytics_data: dict,
        conversations: list[dict],
        period: str = "monthly",
    ) -> bytes:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib.colors import HexColor, white
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table,
            HRFlowable,
        )

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=letter,
            rightMargin=0.75 * inch,
            leftMargin=0.75 * inch,
            topMargin=0.75 * inch,
            bottomMargin=0.75 * inch,
        )

        styles = getSampleStyleSheet()
        BLUE   = HexColor("#1E40AF")
        L_BLUE = HexColor("#DBEAFE")
        GRAY   = HexColor("#6B7280")

        title_s = ParagraphStyle(
            "T", parent=styles["Title"],
            fontSize=22, textColor=BLUE, spaceAfter=4,
        )
        sub_s = ParagraphStyle(
            "S", parent=styles["Normal"],
            fontSize=9, textColor=GRAY, spaceAfter=14,
        )
        sec_s = ParagraphStyle(
            "H", parent=styles["Heading2"],
            fontSize=12, textColor=BLUE, spaceBefore=12, spaceAfter=6,
        )
        note_s = ParagraphStyle(
            "N", parent=styles["Normal"],
            fontSize=8, textColor=GRAY, alignment=1,
        )

        story = []

        # Title block
        story.append(Paragraph("AURA — Analytics Report", title_s))
        story.append(Paragraph(
            f"Period: {period.capitalize()}  |  "
            f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
            sub_s,
        ))
        story.append(HRFlowable(width="100%", thickness=1, color=BLUE))
        story.append(Spacer(1, 0.15 * inch))

        # ── KPI table ──────────────────────────────────────────────────
        story.append(Paragraph("Executive Summary", sec_s))
        total = analytics_data.get("totalConversations", 0)
        unres = analytics_data.get("unresolvedCount", 0)
        flag  = analytics_data.get("flaggedCount", 0)
        res_rate = round((total - unres) / total * 100, 1) if total else 0
        avg_sent = analytics_data.get("avgSentimentScore", 0.5)

        kpi_data = [
            ["Metric", "Value"],
            ["Total Conversations", str(total)],
            ["Unresolved",          str(unres)],
            ["Flagged",             str(flag)],
            ["Resolution Rate",     f"{res_rate}%"],
            ["Avg Sentiment Score", f"{avg_sent:.2f}"],
        ]
        kpi = Table(kpi_data, colWidths=[3.5 * inch, 2.5 * inch])
        kpi.setStyle(self._base_style(BLUE, L_BLUE, GRAY, white))
        story.append(kpi)
        story.append(Spacer(1, 0.2 * inch))

        # ── Intent distribution ────────────────────────────────────────
        top_intents = analytics_data.get("topIntents", [])
        if top_intents:
            story.append(Paragraph("Top Intents", sec_s))
            rows = [["Intent", "Count", "% Share"]]
            denom = total or 1
            for item in top_intents[:8]:
                rows.append([
                    item.get("label", "").replace("_", " ").title(),
                    str(item.get("count", 0)),
                    f"{item.get('count', 0) / denom * 100:.1f}%",
                ])
            t = Table(rows, colWidths=[3.0 * inch, 1.5 * inch, 1.5 * inch])
            t.setStyle(self._base_style(BLUE, L_BLUE, GRAY, white))
            story.append(t)
            story.append(Spacer(1, 0.2 * inch))

        # ── Sentiment trend ────────────────────────────────────────────
        trend = analytics_data.get("sentimentTrend", [])
        if trend:
            story.append(Paragraph("Sentiment Trend", sec_s))
            rows = [["Date", "Positive", "Neutral", "Negative"]]
            for e in trend[:10]:
                rows.append([
                    e.get("date", ""),
                    str(e.get("positive", 0)),
                    str(e.get("neutral", 0)),
                    str(e.get("negative", 0)),
                ])
            t = Table(rows, colWidths=[2.0 * inch, 1.5 * inch, 1.5 * inch, 1.5 * inch])
            t.setStyle(self._base_style(BLUE, L_BLUE, GRAY, white))
            story.append(t)
            story.append(Spacer(1, 0.2 * inch))

        # ── Recent conversations ───────────────────────────────────────
        if conversations:
            story.append(Paragraph(f"Recent Conversations (last {min(len(conversations), 10)})", sec_s))
            rows = [["ID", "Status", "Intent", "Sentiment", "Date"]]
            for c in conversations[:10]:
                cid = c.get("conversationID", "")
                rows.append([
                    (cid[:8] + "…") if len(cid) > 8 else cid,
                    c.get("status", "—"),
                    c.get("topIntent", "—"),
                    c.get("sentiment", "—"),
                    (c.get("startTime") or "")[:10],
                ])
            t = Table(rows, colWidths=[1.1 * inch, 1.0 * inch, 1.7 * inch, 1.2 * inch, 1.5 * inch])
            t.setStyle(self._base_style(BLUE, L_BLUE, GRAY, white, font_size=8))
            story.append(t)

        # Footer
        story.append(Spacer(1, 0.3 * inch))
        story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY))
        story.append(Paragraph(
            "AURA — Automated Understanding and Realtime Analytics  |  NUCES Islamabad  |  FYP 2026",
            note_s,
        ))

        doc.build(story)
        return buf.getvalue()

    @staticmethod
    def _base_style(header_bg, row_bg, grid_color, text_color, font_size: int = 10):
        from reportlab.platypus import TableStyle
        return TableStyle([
            ("BACKGROUND",    (0, 0), (-1, 0), header_bg),
            ("TEXTCOLOR",     (0, 0), (-1, 0), text_color),
            ("FONTNAME",      (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",      (0, 0), (-1, -1), font_size),
            ("ROWBACKGROUNDS",(0, 1), (-1, -1), [text_color, row_bg]),
            ("GRID",          (0, 0), (-1, -1), 0.5, grid_color),
            ("ALIGN",         (1, 0), (-1, -1), "CENTER"),
            ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING",    (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING",   (0, 0), (-1, -1), 8),
        ])

    # ------------------------------------------------------------------
    # CSV
    # ------------------------------------------------------------------
    def generate_csv(self, conversations: list[dict]) -> str:
        output = io.StringIO()
        fieldnames = [
            "conversationID", "customerID", "status",
            "startTime", "endTime", "topIntent", "sentiment", "messageCount",
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for conv in conversations:
            writer.writerow(conv)
        return output.getvalue()


# Singleton
_report_gen: ReportGenerator | None = None


def get_report_generator() -> ReportGenerator:
    global _report_gen
    if _report_gen is None:
        _report_gen = ReportGenerator()
    return _report_gen
