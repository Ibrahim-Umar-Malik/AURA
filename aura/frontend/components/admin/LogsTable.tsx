"use client";
import Link from "next/link";

const STATUS_STYLES: Record<string, string> = {
  Active: "bg-blue-100 text-blue-700",
  Flagged: "bg-red-100 text-red-700",
  Resolved: "bg-green-100 text-green-700",
  Escalated: "bg-purple-100 text-purple-700",
};

const SENTIMENT_STYLES: Record<string, string> = {
  Positive: "bg-green-100 text-green-700",
  Neutral: "bg-blue-100 text-blue-700",
  Negative: "bg-red-100 text-red-700",
};

const INTENT_LABELS: Record<string, string> = {
  billing_inquiry: "Billing Questions",
  technical_support: "Technical Support",
  account_management: "Account Issues",
  product_information: "Product Inquiry",
  complaint: "Complaint",
  cancellation: "Cancellation",
  escalation_request: "Escalation Request",
  general_inquiry: "General Inquiry",
};

function StatusBadge({ status }: { status: string }) {
  const cls = STATUS_STYLES[status] ?? "bg-gray-100 text-gray-600";
  return <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${cls}`}>{status}</span>;
}

function SentimentBadge({ sentiment }: { sentiment?: string | null }) {
  if (!sentiment) return <span className="text-gray-300 text-xs">—</span>;
  const cls = SENTIMENT_STYLES[sentiment] ?? "bg-gray-100 text-gray-600";
  return <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${cls}`}>{sentiment}</span>;
}

export interface ConvSummaryRow {
  conversationID: string;
  customerID: string;
  status: string;
  startTime: string;
  endTime?: string | null;
  topIntent?: string | null;
  intentConfidence?: number | null;
  sentiment?: string | null;
}

interface LogsTableProps {
  conversations: ConvSummaryRow[];
  showExport?: boolean;
  onExport?: () => void;
}

export default function LogsTable({ conversations, showExport, onExport }: LogsTableProps) {
  function formatTime(ts: string) {
    if (!ts) return "—";
    return new Date(ts).toLocaleString("en-US", {
      year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", second: "2-digit",
    });
  }

  function shortenId(id: string) {
    const clean = id.replace(/-/g, "").toUpperCase();
    return "SES-" + clean.slice(0, 7);
  }

  function displayIntent(raw?: string | null, confidence?: number | null) {
    if (!raw) return "—";
    const label = INTENT_LABELS[raw] ?? raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
    const pct = confidence != null ? ` (${Math.round(confidence * 100)}%)` : "";
    const isLow = confidence != null && confidence < 0.65;
    return (
      <span className="flex items-center gap-1.5">
        {label}{pct && <span className="text-gray-400">{pct}</span>}
        {isLow && (
          <svg viewBox="0 0 24 24" fill="#f59e0b" className="w-3.5 h-3.5 flex-shrink-0" aria-label="Low confidence">
            <title>Low confidence</title>
            <path d="M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z" />
          </svg>
        )}
      </span>
    );
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
      <div className="flex items-center justify-between px-5 py-4 border-b border-gray-100">
        <div>
          <h2 className="text-base font-semibold text-gray-800">Recent Conversation Logs</h2>
          <p className="text-xs text-gray-500 mt-0.5">Latest customer interactions and AI analysis</p>
        </div>
        {showExport && (
          <button
            onClick={onExport}
            className="px-4 py-2 text-sm text-white font-medium rounded-lg transition-colors"
            style={{ background: "#f97316" }}
            onMouseEnter={(e) => { (e.currentTarget as HTMLElement).style.background = "#ea6c0a"; }}
            onMouseLeave={(e) => { (e.currentTarget as HTMLElement).style.background = "#f97316"; }}
          >
            Export Logs
          </button>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-100">
              {["Timestamp", "Session ID", "Intent Label", "Sentiment", "Status"].map((h) => (
                <th key={h} className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {conversations.length === 0 && (
              <tr><td colSpan={5} className="text-center py-10 text-gray-400 text-sm">No conversations found</td></tr>
            )}
            {conversations.map((conv) => (
              <tr key={conv.conversationID} className="border-b border-gray-50 hover:bg-gray-50 transition-colors">
                <td className="px-5 py-3.5 text-gray-600 whitespace-nowrap text-xs">{formatTime(conv.startTime)}</td>
                <td className="px-5 py-3.5 font-mono text-gray-700 whitespace-nowrap text-xs">
                  <Link href={`/admin/conversations/${conv.conversationID}`} className="hover:text-orange-500">
                    {shortenId(conv.conversationID)}
                  </Link>
                </td>
                <td className="px-5 py-3.5 text-gray-700 text-xs">
                  {displayIntent(conv.topIntent, conv.intentConfidence)}
                </td>
                <td className="px-5 py-3.5"><SentimentBadge sentiment={conv.sentiment} /></td>
                <td className="px-5 py-3.5"><StatusBadge status={conv.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
