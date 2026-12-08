"use client";
import { useEffect, useState } from "react";
import { peek, remember } from "@/lib/pageCache";
import Link from "next/link";
import toast from "react-hot-toast";
import { listConversationsSummary, downloadCsvExport } from "@/lib/api";
import { RealOnlyToggle, useRealOnly } from "@/lib/realOnly";
import type { ConvSummaryRow } from "@/components/admin/LogsTable";

const STATUS_OPTIONS = ["", "Active", "Resolved", "Flagged", "Escalated"];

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

export default function ConversationsPage() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [conversations, setConversations] = useState<ConvSummaryRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [realOnly] = useRealOnly();

  useEffect(() => {
    load();
  }, [status, page, realOnly]);

  async function load() {
    const key = `conversations:${status}:${page}:${realOnly}`;
    const seen = peek<ConvSummaryRow[]>(key);
    if (seen) setConversations(seen);
    setLoading(!seen);
    try {
      const data = remember(key, await listConversationsSummary(status || undefined, page, 20, realOnly));
      setConversations(data);
    } catch {
      toast.error("Failed to load conversations");
    } finally {
      setLoading(false);
    }
  }

  function formatTime(ts: string) {
    if (!ts) return "—";
    return new Date(ts).toLocaleString("en-US", {
      year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", second: "2-digit",
    });
  }

  function shortenId(id: string) {
    if (!id) return "—";
    const clean = id.replace(/-/g, "").toUpperCase();
    return "SES-" + clean.slice(0, 7);
  }

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Conversation Logs</h1>
          <p className="text-sm text-gray-500 mt-0.5">View detailed conversation history and AI analysis</p>
        </div>
        <RealOnlyToggle />
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
        {/* Toolbar */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-100 gap-4 flex-wrap">
          <div>
            <h2 className="text-base font-semibold text-gray-800">Recent Conversation Logs</h2>
            <p className="text-xs text-gray-500 mt-0.5">Latest customer interactions and AI analysis</p>
          </div>
          <div className="flex items-center gap-3 flex-wrap">
            <select
              value={status}
              onChange={(e) => { setStatus(e.target.value); setPage(1); }}
              className="text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-orange-400 bg-white"
            >
              {STATUS_OPTIONS.map((s) => (
                <option key={s} value={s}>{s || "All Statuses"}</option>
              ))}
            </select>
            <button
              onClick={() => downloadCsvExport(status || undefined)}
              className="px-4 py-2 text-sm text-white font-medium rounded-lg transition-colors"
              style={{ background: "#f97316" }}
              onMouseEnter={(e) => { (e.currentTarget as HTMLElement).style.background = "#ea6c0a"; }}
              onMouseLeave={(e) => { (e.currentTarget as HTMLElement).style.background = "#f97316"; }}
            >
              Export Logs
            </button>
          </div>
        </div>

        {/* Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-100">
                {["Timestamp", "Session ID", "Intent Label", "Sentiment", "Status", ""].map((h) => (
                  <th key={h} className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr>
                  <td colSpan={6} className="text-center py-12 text-gray-400">Loading…</td>
                </tr>
              )}
              {!loading && conversations.length === 0 && (
                <tr>
                  <td colSpan={6} className="text-center py-12 text-gray-400">No conversations found</td>
                </tr>
              )}
              {!loading && conversations.map((conv) => (
                <tr key={conv.conversationID} className="border-b border-gray-50 hover:bg-gray-50 transition-colors">
                  <td className="px-5 py-3.5 text-gray-600 whitespace-nowrap">{formatTime(conv.startTime)}</td>
                  <td className="px-5 py-3.5 font-mono text-gray-700 whitespace-nowrap text-xs">{shortenId(conv.conversationID)}</td>
                  <td className="px-5 py-3.5 text-gray-700 text-xs">
                    {conv.topIntent
                      ? (INTENT_LABELS[conv.topIntent] ?? conv.topIntent.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()))
                      : <span className="text-gray-300">—</span>}
                  </td>
                  <td className="px-5 py-3.5">
                    {conv.sentiment
                      ? <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${SENTIMENT_STYLES[conv.sentiment] ?? "bg-gray-100 text-gray-600"}`}>{conv.sentiment}</span>
                      : <span className="text-gray-300 text-xs">—</span>}
                  </td>
                  <td className="px-5 py-3.5">
                    <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${STATUS_STYLES[conv.status] ?? "bg-gray-100 text-gray-600"}`}>
                      {conv.status}
                    </span>
                  </td>
                  <td className="px-5 py-3.5">
                    <Link
                      href={`/admin/conversations/${conv.conversationID}`}
                      className="text-xs text-orange-500 hover:underline font-medium"
                    >
                      View
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between px-5 py-3 border-t border-gray-100">
          <p className="text-xs text-gray-500">Page {page}</p>
          <div className="flex gap-2">
            <button
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page === 1}
              className="px-3 py-1.5 text-xs border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50"
            >
              Previous
            </button>
            <button
              onClick={() => setPage((p) => p + 1)}
              disabled={conversations.length < 20}
              className="px-3 py-1.5 text-xs border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
