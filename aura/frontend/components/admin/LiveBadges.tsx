const MOOD_STYLES: Record<string, string> = {
  calm: "bg-green-100 text-green-700",
  annoyed: "bg-yellow-100 text-yellow-800",
  frustrated: "bg-orange-100 text-orange-700",
  angry: "bg-red-100 text-red-700",
  abusive: "bg-red-600 text-white",
};

export function MoodBadge({ label }: { label: string }) {
  return (
    <span className={`text-[11px] font-medium px-2 py-0.5 rounded-full capitalize ${MOOD_STYLES[label] ?? "bg-gray-100 text-gray-600"}`}>
      {label}
    </span>
  );
}

export function ModeBadge({ mode, agent }: { mode: "ai" | "human"; agent: string | null }) {
  return mode === "human" ? (
    <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-purple-100 text-purple-700">
      Human · {agent}
    </span>
  ) : (
    <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-blue-100 text-blue-700">AURA (AI)</span>
  );
}

export function timeAgo(iso: string): string {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  return `${Math.floor(s / 3600)}h ago`;
}
