"use client";
import { use, useEffect, useRef, useState } from "react";
import Link from "next/link";
import toast from "react-hot-toast";
import ChatMarkdown from "@/components/ChatMarkdown";
import { ModeBadge, MoodBadge, timeAgo } from "@/components/admin/LiveBadges";
import { backendUrl, openAdminSocket } from "@/lib/api";
import type { LiveChat } from "@/lib/liveAdmin";

interface LiveMessage {
  sender: "customer" | "aura" | "agent" | "system";
  text: string;
  messageID: string | null;
  at: string;
  agent?: string;
  audioUrl?: string | null;
}

/** Stored history marks hand-offs as "[JOINED] ..." AURA/agent messages; show them as system lines. */
function normalise(m: LiveMessage): LiveMessage {
  return /^\[(JOINED|LEFT|RESOLVED|ESCALATED|ASSIGNED)\]/.test(m.text) ? { ...m, sender: "system" } : m;
}

export default function LiveChatConsole({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [chat, setChat] = useState<LiveChat | null>(null);
  const [customerLeft, setCustomerLeft] = useState(false);
  const [me, setMe] = useState<string>("");
  const [messages, setMessages] = useState<LiveMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [connected, setConnected] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let closed = false;
    let retry: ReturnType<typeof setTimeout> | null = null;
    let ping: ReturnType<typeof setInterval> | null = null;

    // Reconnects by itself (tunnels drop quiet sockets); every (re)connect reloads the full history,
    // so messages sent while the socket was down still show up.
    function connect() {
      const ws = openAdminSocket(`/ws/agent/${id}`);
      wsRef.current = ws;
      ws.onopen = () => {
        setConnected(true);
        ping = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ action: "ping" }));
        }, 25000);
      };
      ws.onclose = (e) => {
        if (ping) clearInterval(ping);
        if (wsRef.current !== ws) return;
        setConnected(false);
        if (e.code === 4401) { toast.error("Your session expired. Please sign in again."); return; }
        if (!closed) retry = setTimeout(connect, 2000);
      };
      ws.onmessage = (e) => {
        if (wsRef.current !== ws) return;
        const ev = JSON.parse(e.data);
        switch (ev.type) {
          case "init":
            setMe(ev.agent);
            setChat(ev.chat);
            setCustomerLeft(!ev.chat);
            setMessages(ev.history.map(normalise));
            break;
          case "message":
            setMessages((prev) =>
              ev.message.messageID && prev.some((m) => m.messageID === ev.message.messageID)
                ? prev : [...prev, normalise(ev.message)]);
            break;
          case "chat":
            setChat(ev.chat);
            setCustomerLeft(false);
            break;
          case "customer_left":
            setCustomerLeft(true);
            setChat((c) => (c ? { ...c, mode: "ai", agent: null } : c));
            break;
          case "error":
            toast.error(ev.message);
            break;
        }
      };
    }

    // Coming back to a background tab: reconnect at once if the socket died meanwhile.
    function onVisible() {
      const ws = wsRef.current;
      if (document.visibilityState === "visible" && !closed && (!ws || ws.readyState === WebSocket.CLOSED)) {
        if (retry) clearTimeout(retry);
        connect();
      }
    }

    connect();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      closed = true;
      document.removeEventListener("visibilitychange", onVisible);
      if (retry) clearTimeout(retry);
      if (ping) clearInterval(ping);
      const ws = wsRef.current;
      wsRef.current = null;
      ws?.close();
    };
  }, [id]);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  const send = (payload: object) => wsRef.current?.send(JSON.stringify(payload));
  const iAmHandling = chat?.mode === "human" && chat.agent === me;
  const someoneElse = chat?.mode === "human" && chat.agent !== me;

  function sendMessage() {
    const text = draft.trim();
    if (!text) return;
    send({ action: "message", text });
    setDraft("");
  }

  function resolve() {
    if (confirm("Mark this conversation as resolved? The customer will be told the chat is resolved.")) {
      send({ action: "resolve" });
    }
  }

  return (
    <div className="max-w-4xl mx-auto h-full flex flex-col gap-4">
      {/* Header */}
      <div className="flex items-start gap-3 flex-wrap">
        <Link href="/admin/live" className="text-gray-400 hover:text-gray-600 mt-1">← Live chats</Link>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-xl font-bold text-gray-900">{chat?.customerName ?? "Conversation"}</h1>
            {chat && <ModeBadge mode={chat.mode} agent={chat.agent} />}
            {chat && <MoodBadge label={chat.frustration.label} />}
            {customerLeft && <span className="text-[11px] px-2 py-0.5 rounded-full bg-gray-200 text-gray-600">Customer left</span>}
            {!connected && <span className="text-[11px] text-gray-400">connecting…</span>}
          </div>
          {chat?.alert && (
            <p className="text-sm text-red-600 mt-1">
              Alert: {chat.alert.reason} <span className="text-gray-400">· {timeAgo(chat.alert.at)}</span>
            </p>
          )}
          {chat && chat.frustration.reasons.length > 0 && (
            <p className="text-xs text-gray-500 mt-0.5">Signals: {chat.frustration.reasons.join(", ")}</p>
          )}
        </div>
        <div className="flex gap-2">
          {chat && chat.mode === "ai" && (
            <button onClick={() => send({ action: "takeover" })}
              className="px-4 py-2 rounded-lg text-sm font-semibold text-white shadow-sm" style={{ background: "#f97316" }}>
              Take over chat
            </button>
          )}
          {iAmHandling && (
            <button onClick={() => send({ action: "release" })}
              className="px-4 py-2 rounded-lg text-sm font-medium border border-gray-200 bg-white hover:bg-gray-50">
              Hand back to AURA
            </button>
          )}
          {!customerLeft && !someoneElse && (
            <button onClick={resolve}
              className="px-4 py-2 rounded-lg text-sm font-medium border border-green-200 text-green-700 bg-white hover:bg-green-50">
              Resolve
            </button>
          )}
        </div>
      </div>

      {someoneElse && (
        <p className="text-sm bg-purple-50 text-purple-700 rounded-lg px-4 py-2">
          {chat?.agent} is handling this chat. You can follow along.
        </p>
      )}

      {/* Transcript */}
      <div className="flex-1 min-h-[320px] bg-white rounded-xl border border-gray-100 shadow-sm overflow-y-auto p-5 space-y-3">
        {messages.length === 0 && <p className="text-center text-sm text-gray-400 py-10">No messages yet</p>}
        {messages.map((m, i) => {
          if (m.sender === "system") {
            return (
              <p key={m.messageID ?? i} className="text-center text-xs text-gray-400">
                {m.text.replace(/^\[\w+\]\s*/, "")}
              </p>
            );
          }
          const fromCustomer = m.sender === "customer";
          return (
            <div key={m.messageID ?? i} className={`flex ${fromCustomer ? "justify-start" : "justify-end"}`}>
              <div className="max-w-[75%]">
                <p className={`text-[11px] mb-0.5 ${fromCustomer ? "text-gray-500" : "text-right text-gray-500"}`}>
                  {fromCustomer ? chat?.customerName ?? "Customer" : m.sender === "agent" ? `${m.agent ?? "Agent"} (you${m.agent && m.agent !== me ? "r team" : ""})` : "AURA"}
                  {" · "}{new Date(m.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                </p>
                <div className={`px-4 py-2.5 rounded-2xl text-sm leading-relaxed ${fromCustomer
                  ? "bg-gray-100 text-gray-800 rounded-bl-sm"
                  : m.sender === "agent" ? "bg-purple-600 text-white rounded-br-sm" : "bg-orange-50 text-gray-800 border border-orange-100 rounded-br-sm"}`}>
                  {m.sender === "aura" ? <ChatMarkdown text={m.text} /> : m.text}
                </div>
                {m.audioUrl && <audio controls preload="none" src={backendUrl(m.audioUrl)} className="mt-1 h-8 w-56" />}
              </div>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>

      {/* Reply box */}
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-3">
        {iAmHandling ? (
          <div className="flex gap-2">
            <textarea value={draft} onChange={(e) => setDraft(e.target.value)} rows={2}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); } }}
              placeholder={`Reply to ${chat?.customerName ?? "the customer"}… (Enter to send)`}
              className="flex-1 px-3 py-2 text-sm border border-gray-200 rounded-lg resize-none focus:outline-none focus:border-purple-400" />
            <button onClick={sendMessage} disabled={!draft.trim()}
              className="px-4 rounded-lg text-sm font-semibold text-white bg-purple-600 hover:bg-purple-700 disabled:opacity-40">
              Send
            </button>
          </div>
        ) : (
          <p className="text-sm text-gray-500 text-center py-2">
            {customerLeft
              ? "The customer has left. This transcript is saved under Conversations."
              : someoneElse
                ? "Another agent is replying."
                : "AURA is answering. Take over the chat to reply yourself."}
          </p>
        )}
      </div>
    </div>
  );
}
