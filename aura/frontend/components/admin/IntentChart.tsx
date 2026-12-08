"use client";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import type { IntentCount } from "@/lib/types";

const LABEL_MAP: Record<string, string> = {
  billing_inquiry: "Billing Questions",
  technical_support: "Technical Support",
  account_management: "Account Issues",
  product_information: "Product Inquiry",
  complaint: "Complaint",
  cancellation_request: "Cancellation Request",
  escalation_request: "Escalation Request",
  general_inquiry: "General Inquiry",
};

function toDisplayLabel(raw: string): string {
  return LABEL_MAP[raw] ?? raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

interface IntentChartProps {
  data: IntentCount[];
}

export default function IntentChart({ data }: IntentChartProps) {
  const chartData = data.map((d) => ({
    label: toDisplayLabel(d.label),
    count: d.count,
  }));

  if (chartData.length === 0) {
    return (
      <div className="flex items-center justify-center h-48 text-sm text-gray-400">
        No intent data yet
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={chartData} layout="vertical" margin={{ top: 0, right: 20, bottom: 0, left: 10 }}>
        <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#f0f0f0" />
        <XAxis type="number" tick={{ fontSize: 11, fill: "#6b7280" }} axisLine={false} tickLine={false} />
        <YAxis type="category" dataKey="label" tick={{ fontSize: 11, fill: "#374151" }} axisLine={false} tickLine={false} width={120} />
        <Tooltip
          cursor={{ fill: "#f9fafb" }}
          contentStyle={{ borderRadius: 8, border: "1px solid #e5e7eb", fontSize: 12 }}
        />
        <Bar dataKey="count" fill="#f97316" radius={[0, 4, 4, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
