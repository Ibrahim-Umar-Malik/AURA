"use client";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import toast from "react-hot-toast";
import { openAdminSocket } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";

export interface LiveChat {
  conversationID: string;
  customerName: string;
  mode: "ai" | "human";
  agent: string | null;
  frustration: { level: number; label: string; reasons: string[] };
  alert: { reason: string; label: string; at: string } | null;
  startedAt: string;
  lastMessage: { sender: string; text: string; at: string } | null;
}

interface LiveAdminState {
  connected: boolean;
  chats: LiveChat[];
  /** Live chats flagged for attention that no human has taken over yet. */
  needsAttention: LiveChat[];
}

const LiveAdminContext = createContext<LiveAdminState>({ connected: false, chats: [], needsAttention: [] });

export const useLiveAdmin = () => useContext(LiveAdminContext);

/** Short two-tone chime (Web Audio, no asset needed). Browsers may block it until the page is clicked. */
function chime() {
  try {
    const ctx = new AudioContext();
    [880, 660].forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.15, ctx.currentTime + i * 0.18);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.18 + 0.16);
      osc.connect(gain).connect(ctx.destination);
      osc.start(ctx.currentTime + i * 0.18);
      osc.stop(ctx.currentTime + i * 0.18 + 0.17);
    });
  } catch { /* audio unavailable */ }
}

/** One live connection per admin tab: keeps the chat list current and pops alerts anywhere in the portal. */
export function LiveAdminProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [connected, setConnected] = useState(false);
  const [chats, setChats] = useState<Record<string, LiveChat>>({});
  const wsRef = useRef<WebSocket | null>(null);
  const retryRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const showAlert = useCallback((chat: LiveChat) => {
    chime();
    toast.custom((t) => (
      <div className={`max-w-sm w-full bg-white shadow-lg rounded-xl border-l-4 border-red-500 p-4 ${t.visible ? "opacity-100" : "opacity-0"} transition-opacity`}>
        <p className="text-sm font-semibold text-gray-900">{chat.customerName} needs attention</p>
        <p className="text-xs text-gray-500 mt-0.5">{chat.alert?.reason}</p>
        {chat.lastMessage && (
          <p className="text-xs text-gray-700 mt-2 italic line-clamp-2">&ldquo;{chat.lastMessage.text}&rdquo;</p>
        )}
        <div className="mt-3 flex gap-2">
          <button onClick={() => { toast.dismiss(t.id); router.push(`/admin/live/${chat.conversationID}`); }}
            className="text-xs font-medium px-3 py-1.5 rounded-lg text-white" style={{ background: "#f97316" }}>
            Open chat
          </button>
          <button onClick={() => toast.dismiss(t.id)} className="text-xs px-3 py-1.5 rounded-lg text-gray-500 hover:bg-gray-100">
            Dismiss
          </button>
        </div>
      </div>
    ), { duration: 20000, position: "top-right" });
  }, [router]);

  useEffect(() => {
    let closed = false;

    function connect() {
      if (!isLoggedIn()) return;
      const ws = openAdminSocket("/ws/admin/live");
      wsRef.current = ws;
      ws.onopen = () => setConnected(true);
      // Tunnels and proxies close sockets that stay quiet for ~100 s; a ping keeps this one open.
      const ping = setInterval(() => { if (ws.readyState === WebSocket.OPEN) ws.send("ping"); }, 25000);
      ws.addEventListener("close", () => clearInterval(ping));
      ws.onmessage = (e) => {
        const ev = JSON.parse(e.data);
        if (ev.type === "snapshot") {
          setChats(Object.fromEntries(ev.chats.map((c: LiveChat) => [c.conversationID, c])));
        } else if (ev.type === "chat_started" || ev.type === "chat_updated" || ev.type === "alert") {
          setChats((prev) => ({ ...prev, [ev.chat.conversationID]: ev.chat }));
          if (ev.type === "alert") showAlert(ev.chat);
        } else if (ev.type === "chat_ended") {
          setChats((prev) => {
            const next = { ...prev };
            delete next[ev.conversationID];
            return next;
          });
        }
      };
      ws.onclose = (e) => {
        setConnected(false);
        if (closed || e.code === 4401) return;          // logged out / token expired: don't hammer
        retryRef.current = setTimeout(connect, 3000);
      };
    }

    connect();
    return () => {
      closed = true;
      if (retryRef.current) clearTimeout(retryRef.current);
      wsRef.current?.close();
    };
  }, [showAlert]);

  const list = Object.values(chats).sort((a, b) =>
    (b.alert ? 1 : 0) - (a.alert ? 1 : 0) || b.startedAt.localeCompare(a.startedAt));
  const needsAttention = list.filter((c) => c.alert && c.mode === "ai");

  return (
    <LiveAdminContext.Provider value={{ connected, chats: list, needsAttention }}>
      {children}
    </LiveAdminContext.Provider>
  );
}
