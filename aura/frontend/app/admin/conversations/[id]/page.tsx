"use client";
import { use, useEffect, useState } from "react";
import Link from "next/link";
import toast from "react-hot-toast";
import { backendUrl, getConversation, updateConversationStatus } from "@/lib/api";
import type { ConversationDetail } from "@/lib/types";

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

export default function ConversationDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [conv, setConv] = useState<ConversationDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getConversation(id)
      .then(setConv)
      .catch(() => toast.error("Failed to load conversation"))
      .finally(() => setLoading(false));
  }, [id]);

  async function handleStatusChange(newStatus: string) {
    try {
      await updateConversationStatus(id, newStatus);
      toast.success(`Status updated to ${newStatus}`);
      setConv((c) => c ? { ...c, status: newStatus } : c);
    } catch {
      toast.error("Failed to update status");
    }
  }

  if (loading) return <div className="flex items-center justify-center h-64 text-gray-400">Loading…</div>;
  if (!conv) return <div className="text-center py-20 text-gray-400">Conversation not found</div>;

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div className="flex items-center gap-3">
        <Link href="/admin/conversations" className="text-gray-400 hover:text-gray-600">
          ← Back
        </Link>
        <div className="flex-1">
          <h1 className="text-xl font-bold text-gray-900">Conversation Detail</h1>
          <p className="text-xs text-gray-500 font-mono">{id}</p>
        </div>
        <span className={`px-3 py-1 rounded-full text-sm font-medium ${STATUS_STYLES[conv.status] ?? "bg-gray-100 text-gray-600"}`}>
          {conv.status}
        </span>
        <select
          onChange={(e) => handleStatusChange(e.target.value)}
          className="text-sm border border-gray-200 rounded-lg px-3 py-1.5 bg-white"
          defaultValue=""
        >
          <option value="" disabled>Change status…</option>
          {["Active", "Resolved", "Flagged", "Escalated"].map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
      </div>

      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-100">
          <p className="text-sm text-gray-500">Started: {new Date(conv.startTime).toLocaleString()}</p>
          {(conv.alertReason || conv.handledBy) && (
            <p className="text-sm mt-1 flex flex-wrap gap-x-4">
              {conv.alertReason && <span className="text-red-600">Alert: {conv.alertReason}{conv.alertLevel ? ` (${conv.alertLevel})` : ""}</span>}
              {conv.handledBy && <span className="text-purple-700">Taken over by {conv.handledBy}</span>}
            </p>
          )}
        </div>
        <div className="p-5 space-y-4 max-h-[60vh] overflow-y-auto">
          {conv.messages.length === 0 && (
            <p className="text-center text-gray-400 text-sm py-10">No messages</p>
          )}
          {conv.messages.map((msg) => {
            const isCustomer = msg.senderType === "Customer";
            if (/^\[(JOINED|LEFT|RESOLVED|ESCALATED|ASSIGNED)\]/.test(msg.messageText)) {
              return (
                <p key={msg.messageID} className="text-center text-xs text-gray-400">
                  {msg.messageText.replace(/^\[\w+\]\s*/, "")}
                </p>
              );
            }
            const isAgent = msg.senderType === "Agent";
            return (
              <div key={msg.messageID} className={`flex ${isCustomer ? "justify-end" : "justify-start"}`}>
                <div className={`max-w-lg rounded-2xl px-4 py-3 ${isCustomer ? "text-white" : isAgent ? "bg-purple-600 text-white" : "bg-gray-100 text-gray-800"}`}
                  style={{ background: isCustomer ? "#f97316" : undefined }}>
                  {isAgent && <p className="text-[11px] font-medium opacity-80 mb-1">Human agent</p>}
                  {msg.audioUrl && (
                    <p className="flex items-center gap-1 text-[11px] font-medium uppercase tracking-wide opacity-75 mb-1">
                      <svg viewBox="0 0 24 24" fill="currentColor" className="w-3.5 h-3.5">
                        {isCustomer
                          ? <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2z" />
                          : <path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 7.97v8.05c1.48-.73 2.5-2.25 2.5-4.02z" />}
                      </svg>
                      {isCustomer ? "Voice message · transcript" : "Spoken reply"}
                    </p>
                  )}
                  <p className="text-sm leading-relaxed">{msg.messageText}</p>
                  {msg.audioUrl && (
                    <audio controls preload="none" src={backendUrl(msg.audioUrl)} className="mt-2 h-9 w-64 max-w-full" />
                  )}
                  <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                    <span className="text-xs opacity-70">{new Date(msg.timestamp).toLocaleTimeString()}</span>
                    {msg.intent && (
                      <span className="text-xs bg-white/20 px-2 py-0.5 rounded-full">{msg.intent}</span>
                    )}
                    {msg.sentiment && (
                      <span className={`text-xs px-2 py-0.5 rounded-full ${SENTIMENT_STYLES[msg.sentiment] ?? "bg-gray-200"}`}>
                        {msg.sentiment}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
