"use client";
import { useEffect, useState } from "react";
import { peek, remember } from "@/lib/pageCache";
import toast from "react-hot-toast";
import { getAnalytics, getAnalyticsDetail, listConversationsSummary, downloadCsvExport, downloadPdfReport } from "@/lib/api";
import { RealOnlyToggle, useRealOnly } from "@/lib/realOnly";
import StatCard from "@/components/admin/StatCard";
import IntentChart from "@/components/admin/IntentChart";
import LogsTable from "@/components/admin/LogsTable";
import type { ConvSummaryRow } from "@/components/admin/LogsTable";
import type { AnalyticsSummary, AnalyticsDetail } from "@/lib/types";

const PERIODS = ["daily", "weekly", "monthly"] as const;
type Period = (typeof PERIODS)[number];

export default function DashboardPage() {
  const [period, setPeriod] = useState<Period>("daily");
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [detail, setDetail] = useState<AnalyticsDetail | null>(null);
  const [conversations, setConversations] = useState<ConvSummaryRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [realOnly] = useRealOnly();

  useEffect(() => {
    loadData();
  }, [period, realOnly]);

  async function loadData() {
    const key = `dashboard:${period}:${realOnly}`;
    const seen = peek<[AnalyticsSummary, AnalyticsDetail, ConvSummaryRow[]]>(key);
    if (seen) { setSummary(seen[0]); setDetail(seen[1]); setConversations(seen[2]); }
    setLoading(!seen);       // show the last numbers right away; refresh quietly
    try {
      const [s, d, c] = remember(key, await Promise.all([
        getAnalytics(period, realOnly),
        getAnalyticsDetail(period, realOnly),
        listConversationsSummary(undefined, 1, 6, realOnly),
      ]));
      setSummary(s);
      setDetail(d);
      setConversations(c);
    } catch {
      toast.error("Failed to load analytics");
    } finally {
      setLoading(false);
    }
  }

  function handleExport() {
    downloadCsvExport().catch(() => toast.error("Export failed"));
  }

  // avgSentimentScore is 0..1 (Negative 0, Neutral 0.5, Positive 1); describe it from its value.
  const sentimentPct = summary ? Math.round(summary.avgSentimentScore * 100) : 0;
  const sentimentLabel = !summary || (summary.totalConversations ?? 0) === 0 ? "No messages yet"
    : sentimentPct >= 60 ? "Mostly positive" : sentimentPct <= 40 ? "Mostly negative" : "Mostly neutral";

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Analytics Overview</h1>
          <p className="text-sm text-gray-500 mt-0.5">Monitor AI performance and customer interaction metrics</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <RealOnlyToggle />
          <div className="flex gap-1 bg-white rounded-lg border border-gray-200 p-1">
            {PERIODS.map((p) => (
              <button
                key={p}
                onClick={() => setPeriod(p)}
                className="px-4 py-1.5 text-sm rounded-md transition-colors capitalize"
                style={{
                  background: period === p ? "#f97316" : "transparent",
                  color: period === p ? "#fff" : "#6b7280",
                  fontWeight: period === p ? 600 : 400,
                }}
              >
                {p}
              </button>
            ))}
          </div>
          <button
            onClick={() => downloadPdfReport(period).catch(() => toast.error("Report download failed"))}
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium bg-white border border-gray-200 rounded-lg text-gray-700 hover:border-orange-300 hover:text-orange-600 transition-colors"
          >
            <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
              <path d="M5 20h14v-2H5v2zM19 9h-4V3H9v6H5l7 7 7-7z" />
            </svg>
            PDF report
          </button>
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard
          title="Total Conversations"
          value={loading ? "—" : (summary?.totalConversations ?? 0).toLocaleString()}
          change={detail ? `${Math.round(detail.resolutionRate)}% resolved · ${detail.storeChats ?? 0} from the store` : undefined}
          changePositive
          iconBg="#3b82f6"
          icon={
            <svg viewBox="0 0 24 24" fill="currentColor" className="w-6 h-6">
              <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z" />
            </svg>
          }
        />
        <StatCard
          title="Customer Sentiment"
          value={loading ? "—" : `${sentimentPct}%`}
          subtitle={`${sentimentLabel} (0% negative · 50% neutral · 100% positive)`}
          iconBg="#22c55e"
          icon={
            <svg viewBox="0 0 24 24" fill="currentColor" className="w-6 h-6">
              <path d="M3.5 18.49l6-6.01 4 4L22 6.92l-1.41-1.41-7.09 7.97-4-4L2 16.99z" />
            </svg>
          }
          extra={
            <div className="w-full bg-gray-100 rounded-full h-1.5 mt-1">
              <div
                className="h-1.5 rounded-full"
                style={{ background: sentimentPct >= 60 ? "#22c55e" : sentimentPct <= 40 ? "#ef4444" : "#f59e0b", width: `${Math.min(sentimentPct, 100)}%` }}
              />
            </div>
          }
        />
        <StatCard
          title="Unresolved Queries"
          value={loading ? "—" : (summary?.unresolvedCount ?? 0)}
          change={detail ? `${detail.escalatedCount} escalated to a human` : undefined}
          changePositive={false}
          iconBg="#f97316"
          icon={
            <svg viewBox="0 0 24 24" fill="currentColor" className="w-6 h-6">
              <path d="M11.99 2C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z" />
            </svg>
          }
        />
        <StatCard
          title="Messages Exchanged"
          value={loading ? "—" : (detail?.totalMessages ?? 0).toLocaleString()}
          change={detail ? `${detail.intentHighConfidenceRate.toFixed(1)}% classified with high confidence` : undefined}
          changePositive
          iconBg="#8b5cf6"
          icon={
            <svg viewBox="0 0 24 24" fill="currentColor" className="w-6 h-6">
              <path d="M20 13H4c-.55 0-1 .45-1 1v6c0 .55.45 1 1 1h16c.55 0 1-.45 1-1v-6c0-.55-.45-1-1-1zm-2 6H6v-4h12v4zM20 3H4c-.55 0-1 .45-1 1v6c0 .55.45 1 1 1h16c.55 0 1-.45 1-1V4c0-.55-.45-1-1-1zm-2 6H6V5h12v4z" />
            </svg>
          }
        />
      </div>

      {/* Chart + Table */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Intent Chart */}
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
          <h2 className="text-base font-semibold text-gray-800 mb-1">Top Customer Intents</h2>
          <p className="text-xs text-gray-500 mb-4">Most frequent conversation topics</p>
          {loading ? (
            <div className="h-48 flex items-center justify-center text-gray-400 text-sm">Loading…</div>
          ) : (
            <IntentChart data={summary?.topIntents ?? []} />
          )}
        </div>

        {/* Conversation Logs */}
        <LogsTable
          conversations={loading ? [] : conversations}
          showExport
          onExport={handleExport}
        />
      </div>
    </div>
  );
}
