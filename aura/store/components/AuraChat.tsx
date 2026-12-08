"use client";
/**
 * AURA chat widget for the store. Connects to the AURA backend over WebSocket with a signed token
 * from /api/aura-token so AURA knows the signed-in customer (orders, cart) without seeing any password.
 */
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const WS_BASE = process.env.NEXT_PUBLIC_AURA_WS_URL ?? "ws://localhost:8001";
const RETURN_REASONS = ["Wrong size", "Damaged or defective", "Not as described", "Wrong item received", "Incomplete order"];

interface OrderCard { kind: "order"; orderNumber: string; status: string; placedAt: string; total: string; items: string[]; tracking?: string | null; url: string }
interface ProductCard { kind: "product"; name: string; price: string; url: string; colors: string[]; sizes: string[]; soldOut?: boolean }
interface CartCard { kind: "cart"; items: string[]; subtotal: string; url: string }
type Card = OrderCard | ProductCard | CartCard;
interface Action { kind: "return_item"; orderNumber: string; itemId: number; label: string }

interface Msg {
  id: string; role: "user" | "aura" | "agent" | "system"; text: string;
  cards?: Card[]; actions?: Action[]; agent?: string; limited?: boolean;
}

const SUGGESTIONS = ["Where is my order?", "Do you have the hoodie in M?", "How do returns work?", "I want to return an item"];

export default function AuraChat() {
  const [open, setOpen] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [status, setStatus] = useState<"idle" | "connecting" | "online" | "offline">("idle");
  const [typing, setTyping] = useState(false);
  const [agent, setAgent] = useState<string | null>(null);
  const [returnFor, setReturnFor] = useState<Action | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const push = useCallback((m: Omit<Msg, "id">) => setMsgs((p) => [...p, { ...m, id: `${Date.now()}-${Math.random()}` }]), []);

  const connect = useCallback(async () => {
    setStatus("connecting");
    let sid = localStorage.getItem("aw_aura_sid");
    if (!sid) { sid = crypto.randomUUID(); localStorage.setItem("aw_aura_sid", sid); }
    let token = "", name = "", wsBase = WS_BASE, online = true;
    try {
      const r = await fetch("/api/aura-token", { cache: "no-store" });
      const d = await r.json();
      ({ token, name } = d);
      wsBase = d.ws || WS_BASE;
      online = d.online !== false;
    } catch { /* AURA still works as a guest */ }
    if (!online) { setStatus("offline"); return; }
    const q = new URLSearchParams({ token, name: name || "Guest", source: "store" });
    const ws = new WebSocket(`${wsBase}/ws/chat/${sid}?${q}`);
    wsRef.current = ws;
    ws.onopen = () => { if (wsRef.current === ws) setStatus("online"); };
    ws.onclose = () => { if (wsRef.current === ws) { setStatus("offline"); setTyping(false); } };
    ws.onerror = () => { if (wsRef.current === ws) setStatus("offline"); };
    ws.onmessage = (e) => {
      if (wsRef.current !== ws) return;
      const d = JSON.parse(e.data);
      switch (d.type) {
        case "greeting":
          push({ role: "aura", text: d.message, cards: d.cards });
          return;
        case "agent_joined":
          setAgent(d.agent); setTyping(false);
          push({ role: "system", text: `${d.agent} from our support team joined the chat.` });
          return;
        case "agent_message":
          setTyping(false);
          push({ role: "agent", text: d.text, agent: d.agent });
          return;
        case "agent_left":
          setAgent(null);
          push({ role: "system", text: d.reason === "resolved" ? `${d.agent} left the chat.` : "You're back with AURA." });
          return;
        case "resolved":
          setTyping(false);
          push({ role: "system", text: "Our team marked this conversation as resolved. Thank you!" });
          return;
        case "action_result":
          setTyping(false);
          push({ role: "aura", text: d.message, cards: d.cards });
          return;
        case "transcript": case "audio": case "audio_error": case "voice_error":
          return;
      }
      setTyping(false);
      push({ role: "aura", text: d.message ?? "", cards: d.cards, actions: d.actions, limited: d.simulated === true });
    };
  }, [push]);

  useEffect(() => { if (open && status === "idle") void connect(); }, [open, status, connect]);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, typing, returnFor]);
  useEffect(() => () => wsRef.current?.close(), []);

  function send(text: string) {
    const t = text.trim();
    const ws = wsRef.current;
    if (!t || !ws || ws.readyState !== WebSocket.OPEN) return;
    push({ role: "user", text: t });
    ws.send(JSON.stringify({ message: t }));
    setInput("");
    if (!agent) setTyping(true);
  }

  function submitReturn(a: Action, reason: string, method: string) {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    push({ role: "user", text: `Return: ${a.label} (${reason}, ${method === "pickup" ? "home pickup" : "drop-off"})` });
    ws.send(JSON.stringify({ type: "action", action: "return_item", order_number: a.orderNumber, item_id: a.itemId, reason, method }));
    setReturnFor(null);
    setTyping(true);
  }

  return (
    <>
      {!open && (
        <button onClick={() => setOpen(true)} aria-label="Chat with AURA"
          className="fixed bottom-5 right-5 z-40 flex items-center gap-2 bg-ink text-white pl-4 pr-5 h-12 rounded-full shadow-lg hover:bg-[#333]">
          <span className="w-2.5 h-2.5 rounded-full bg-accent" />
          <span className="text-sm font-semibold">Ask AURA</span>
        </button>
      )}
      {open && (
        <div role="dialog" aria-label="AURA support chat"
          className="fixed z-50 inset-0 sm:inset-auto sm:bottom-5 sm:right-5 sm:w-[380px] sm:h-[600px] sm:max-h-[calc(100vh-40px)] bg-white sm:rounded-2xl shadow-2xl flex flex-col overflow-hidden border border-line">
          <div className="bg-ink text-white px-4 py-3 flex items-center gap-3">
            <span className="w-9 h-9 rounded-full bg-accent flex items-center justify-center font-display font-extrabold">A</span>
            <div className="flex-1">
              <p className="font-semibold text-sm">{agent ? `${agent} · Support team` : "AURA · Support assistant"}</p>
              <p className="text-[11px] text-white/60">
                {status === "online" ? (agent ? "A person is helping you" : "Online · usually replies in seconds") : status === "connecting" ? "Connecting…" : "Offline"}
              </p>
            </div>
            <button onClick={() => setOpen(false)} className="text-2xl leading-none px-1" aria-label="Close chat">×</button>
          </div>

          <div className="flex-1 overflow-y-auto px-3 py-4 space-y-3 bg-mist/60">
            {msgs.length === 0 && (
              <div className="text-sm text-center text-muted px-4 pt-6">
                <p className="font-semibold text-ink">Hi! I&apos;m AURA.</p>
                <p className="mt-1">I can track your orders, check sizes and stock, and start returns.</p>
              </div>
            )}
            {msgs.map((m) => <Bubble key={m.id} m={m} onReturn={setReturnFor} />)}
            {returnFor && <ReturnForm action={returnFor} onSubmit={submitReturn} onCancel={() => setReturnFor(null)} />}
            {typing && <div className="flex gap-1 px-3 py-2 bg-white w-fit rounded-2xl">{[0, 1, 2].map((i) => <span key={i} className="w-1.5 h-1.5 rounded-full bg-muted animate-bounce" style={{ animationDelay: `${i * 0.15}s` }} />)}</div>}
            <div ref={bottom} />
          </div>

          {msgs.filter((m) => m.role === "user").length === 0 && status === "online" && (
            <div className="px-3 pt-2 flex flex-wrap gap-1.5 border-t border-line bg-white">
              {SUGGESTIONS.map((s) => <button key={s} onClick={() => send(s)} className="text-xs border border-line rounded-full px-3 py-1.5 hover:border-ink">{s}</button>)}
            </div>
          )}
          <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="p-3 bg-white flex gap-2 border-t border-line">
            <input value={input} onChange={(e) => setInput(e.target.value)} placeholder={status === "offline" ? "AURA is offline" : "Type your message…"}
              disabled={status !== "online"} className="flex-1 h-11 px-3 border border-line rounded-full text-sm focus:outline-none focus:border-ink disabled:bg-mist" aria-label="Message" />
            {status === "offline"
              ? <button type="button" onClick={() => void connect()} className="px-4 h-11 rounded-full bg-ink text-white text-xs font-semibold">Retry</button>
              : <button disabled={!input.trim() || status !== "online"} className="w-11 h-11 rounded-full bg-accent text-white flex items-center justify-center disabled:opacity-40" aria-label="Send">
                  <svg viewBox="0 0 24 24" className="w-5 h-5" fill="currentColor"><path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" /></svg>
                </button>}
          </form>
          <p className="text-[10px] text-muted text-center pb-2 bg-white">Chats are stored to improve support · <Link href="/help/privacy" className="underline">Privacy</Link></p>
        </div>
      )}
    </>
  );
}

function Bubble({ m, onReturn }: { m: Msg; onReturn: (a: Action) => void }) {
  if (m.role === "system") return <p className="text-[11px] text-center text-muted">{m.text}</p>;
  const mine = m.role === "user";
  return (
    <div className={`flex flex-col ${mine ? "items-end" : "items-start"}`}>
      {m.role === "agent" && <p className="text-[10px] text-muted mb-0.5 ml-1">{m.agent} · Support team</p>}
      <div className={`max-w-[85%] px-3.5 py-2.5 text-sm rounded-2xl ${mine ? "bg-ink text-white rounded-br-sm" : m.role === "agent" ? "bg-purple-50 border border-purple-100 rounded-bl-sm" : "bg-white rounded-bl-sm shadow-sm"}`}>
        {mine || m.role === "agent" ? <span className="whitespace-pre-line">{m.text}</span> : (
          <div className="[&_p]:mb-1.5 [&_p:last-child]:mb-0 [&_ol]:list-decimal [&_ol]:pl-4 [&_ul]:list-disc [&_ul]:pl-4 [&_strong]:font-semibold [&_a]:underline">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.text}</ReactMarkdown>
          </div>
        )}
      </div>
      {m.cards?.map((c, i) => <CardView key={i} c={c} />)}
      {m.actions && m.actions.length > 0 && (
        <div className="mt-1.5 flex flex-col gap-1.5 w-[85%]">
          {m.actions.map((a) => (
            <button key={`${a.orderNumber}-${a.itemId}`} onClick={() => onReturn(a)}
              className="text-left text-xs border border-ink bg-white rounded-lg px-3 py-2 hover:bg-ink hover:text-white">↩ Return {a.label}</button>
          ))}
        </div>
      )}
      {m.limited && <p className="text-[10px] text-amber-700 mt-1 ml-1">AURA&apos;s AI model is starting up, so this is a basic answer.</p>}
    </div>
  );
}

function CardView({ c }: { c: Card }) {
  const box = "mt-1.5 w-[85%] bg-white border border-line rounded-lg p-3 text-xs";
  if (c.kind === "order") {
    return (
      <Link href={c.url} className={`${box} block hover:border-ink`}>
        <div className="flex justify-between font-semibold"><span>{c.orderNumber}</span><span className="text-accent">{c.status}</span></div>
        <p className="text-muted mt-0.5">{c.placedAt} · {c.total}</p>
        <ul className="mt-1.5 space-y-0.5">{c.items.map((i) => <li key={i}>• {i}</li>)}</ul>
        {c.tracking && <p className="mt-1.5 font-mono">{c.tracking}</p>}
      </Link>
    );
  }
  if (c.kind === "product") {
    return (
      <Link href={c.url} className={`${box} block hover:border-ink`}>
        <div className="flex justify-between font-semibold"><span>{c.name}</span><span>{c.price}</span></div>
        <p className="text-muted mt-0.5">{c.colors.join(", ")}</p>
        <p className="mt-1">{c.soldOut ? <span className="text-sale">Sold out</span> : <>In stock: {c.sizes.join(", ")}</>}</p>
      </Link>
    );
  }
  return (
    <Link href={c.url} className={`${box} block hover:border-ink`}>
      <p className="font-semibold">Your bag · {c.subtotal}</p>
      <ul className="mt-1 space-y-0.5">{c.items.map((i) => <li key={i}>• {i}</li>)}</ul>
      <p className="mt-1.5 underline">Go to checkout →</p>
    </Link>
  );
}

function ReturnForm({ action, onSubmit, onCancel }: { action: Action; onSubmit: (a: Action, reason: string, method: string) => void; onCancel: () => void }) {
  const [reason, setReason] = useState("");
  const [method, setMethod] = useState("pickup");
  return (
    <div className="bg-white border border-ink rounded-lg p-3 text-xs space-y-2 w-[85%]">
      <p className="font-semibold">Return {action.label}</p>
      <select value={reason} onChange={(e) => setReason(e.target.value)} className="w-full h-9 border border-line px-2" aria-label="Return reason">
        <option value="" disabled>Why are you returning it?</option>
        {RETURN_REASONS.map((r) => <option key={r}>{r}</option>)}
      </select>
      <div className="flex gap-3">
        <label className="flex items-center gap-1"><input type="radio" checked={method === "pickup"} onChange={() => setMethod("pickup")} /> Home pickup</label>
        <label className="flex items-center gap-1"><input type="radio" checked={method === "dropoff"} onChange={() => setMethod("dropoff")} /> Drop-off</label>
      </div>
      <div className="flex gap-2">
        <button disabled={!reason} onClick={() => onSubmit(action, reason, method)} className="flex-1 h-9 bg-ink text-white font-semibold disabled:opacity-40">Confirm return</button>
        <button onClick={onCancel} className="h-9 px-3 border border-line">Cancel</button>
      </div>
    </div>
  );
}
