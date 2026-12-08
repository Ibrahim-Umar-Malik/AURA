"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useLiveAdmin } from "@/lib/liveAdmin";
import { ModeBadge, MoodBadge, timeAgo } from "@/components/admin/LiveBadges";

export default function LiveChatsPage() {
  const { connected, chats, needsAttention } = useLiveAdmin();
  const [, tick] = useState(0);
  useEffect(() => {            // keep "2m ago" labels fresh
    const t = setInterval(() => tick((n) => n + 1), 15000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="flex items-center gap-3">
        <div className="flex-1">
          <h1 className="text-xl font-bold text-gray-900">Live Chats</h1>
          <p className="text-sm text-gray-500">
            Customers chatting right now. Chats where someone is abusive, frustrated or impatient are flagged
            here and pop up as alerts anywhere in the portal.
          </p>
        </div>
        <span className="flex items-center gap-1.5 text-xs text-gray-500">
          <span className={`w-2 h-2 rounded-full ${connected ? "bg-green-500" : "bg-gray-400"}`} />
          {connected ? "Live" : "Reconnecting…"}
        </span>
      </div>

      <div className="grid grid-cols-3 gap-3">
        {[
          ["Active chats", chats.length],
          ["Need attention", needsAttention.length],
          ["With a human", chats.filter((c) => c.mode === "human").length],
        ].map(([label, value]) => (
          <div key={label} className="bg-white rounded-xl border border-gray-100 shadow-sm px-4 py-3">
            <p className="text-xs text-gray-500">{label}</p>
            <p className="text-2xl font-bold text-gray-900">{value}</p>
          </div>
        ))}
      </div>

      {chats.length === 0 ? (
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm py-16 text-center text-sm text-gray-400">
          No customers are chatting right now.
        </div>
      ) : (
        <ul className="space-y-3">
          {chats.map((c) => {
            const flagged = Boolean(c.alert) && c.mode === "ai";
            return (
              <li key={c.conversationID}>
                <Link href={`/admin/live/${c.conversationID}`}
                  className={`block bg-white rounded-xl border shadow-sm px-5 py-4 hover:border-orange-300 transition-colors ${flagged ? "border-red-300 ring-1 ring-red-200" : "border-gray-100"}`}>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="w-8 h-8 rounded-full bg-gray-200 flex items-center justify-center text-sm font-semibold text-gray-600">
                      {c.customerName[0]?.toUpperCase() ?? "?"}
                    </span>
                    <span className="font-semibold text-gray-900">{c.customerName}</span>
                    <ModeBadge mode={c.mode} agent={c.agent} />
                    <MoodBadge label={c.frustration.label} />
                    <span className="ml-auto text-xs text-gray-400">started {timeAgo(c.startedAt)}</span>
                  </div>
                  {c.alert && (
                    <p className={`mt-2 text-sm font-medium ${flagged ? "text-red-600" : "text-gray-500"}`}>
                      {flagged ? "Needs attention: " : "Flagged: "}{c.alert.reason}
                      <span className="font-normal text-gray-400"> · {timeAgo(c.alert.at)}</span>
                    </p>
                  )}
                  {c.lastMessage && (
                    <p className="mt-1.5 text-sm text-gray-600 truncate">
                      <span className="text-gray-400 capitalize">{c.lastMessage.sender === "aura" ? "AURA" : c.lastMessage.sender}: </span>
                      {c.lastMessage.text}
                    </p>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
