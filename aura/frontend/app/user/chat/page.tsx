"use client";
import { useEffect, useRef, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import toast from "react-hot-toast";
import ChatMarkdown from "@/components/ChatMarkdown";
import VoiceModeDialog, { type VoiceMode } from "@/components/VoiceModeDialog";
import { getUserSession, clearUserSession } from "@/lib/auth";
import { backendUrl, getChatWsUrl, getVoiceStatus } from "@/lib/api";
import { blobToBase64, useVoiceRecorder } from "@/lib/useVoiceRecorder";

interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "agent" | "system";
  agentName?: string;       // human support agent who wrote the message
  text: string;
  intent?: string;
  sentiment?: string;
  confidence?: number;
  sources?: string[];
  serverId?: string;        // backend messageID (links the spoken reply to its text)
  audioUrl?: string;        // voice recording / spoken reply
  audioPending?: boolean;   // spoken reply still being generated
  autoplay?: boolean;
  transcribing?: boolean;   // user's voice message awaiting its transcript
  limited?: boolean;        // template fallback: the LLM server was unreachable
  timestamp: Date;
}

function formatSeconds(s: number) {
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

type ConnectionStatus = "connecting" | "connected" | "disconnected" | "error";

const SUGGESTED = [
  "How can I track my order?",
  "What is your return policy?",
  "Can I pay in instalments?",
  "Is Premium worth it?",
];

export default function ChatPage() {
  const router = useRouter();
  const [session, setSession] = useState<{ sessionId: string; name: string } | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [status, setStatus] = useState<ConnectionStatus>("connecting");
  const [isTyping, setIsTyping] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Voice
  const recorder = useVoiceRecorder();
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [voiceMode, setVoiceMode] = useState<VoiceMode | null>(null);
  const [showVoiceDialog, setShowVoiceDialog] = useState(false);
  const voiceModeRef = useRef<VoiceMode | null>(null);
  // Set while a human support agent has taken over the chat (AURA is silent then).
  const [humanAgent, setHumanAgent] = useState<string | null>(null);
  const humanAgentRef = useRef<string | null>(null);
  const pendingVoiceIdRef = useRef<string | null>(null);

  useEffect(() => {
    const s = getUserSession();
    if (!s) { router.replace("/user/login"); return; }
    setSession(s);
    connect(s.sessionId, s.name);
    getVoiceStatus().then((v) => setVoiceEnabled(v.enabled)).catch(() => setVoiceEnabled(false));
    return () => wsRef.current?.close();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isTyping]);

  function connect(sessionId: string, name?: string) {
    setStatus("connecting");
    const url = getChatWsUrl(sessionId, name);
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      if (wsRef.current !== ws) return;
      setStatus("connected");
      addSystemMessage("Connected to AURA. How can I help you today?");
    };

    ws.onmessage = (event) => {
      if (wsRef.current !== ws) return;
      let data;
      try {
        data = JSON.parse(event.data);
      } catch {
        setIsTyping(false);
        addMessage({ role: "assistant", text: event.data });
        return;
      }

      switch (data.type) {
        case "transcript": {        // our voice message, now transcribed (AURA is still thinking)
          const localId = pendingVoiceIdRef.current;
          pendingVoiceIdRef.current = null;
          updateMessage((m) => m.id === localId,
            { text: data.text, transcribing: false, serverId: data.message_id });
          return;
        }
        case "voice_error": {
          const localId = pendingVoiceIdRef.current;
          pendingVoiceIdRef.current = null;
          setMessages((prev) => prev.filter((m) => m.id !== localId));
          setIsTyping(false);
          toast.error(data.message ?? "Voice message failed");
          return;
        }
        case "audio":               // spoken reply ready (Speech to Speech)
          updateMessage((m) => m.serverId === data.message_id,
            { audioUrl: backendUrl(data.audio_url), audioPending: false, autoplay: true });
          return;
        case "agent_joined":         // a human took over from AURA
          humanAgentRef.current = data.agent;
          setHumanAgent(data.agent);
          setIsTyping(false);
          addSystemMessage(`${data.agent} from our support team has joined the chat.`);
          return;
        case "agent_message":
          setIsTyping(false);
          addMessage({ role: "agent", text: data.text, agentName: data.agent, serverId: data.message_id });
          return;
        case "agent_left":
          humanAgentRef.current = null;
          setHumanAgent(null);
          addSystemMessage(data.reason === "resolved"
            ? `${data.agent} has left the chat.`
            : "You're back with AURA, our AI assistant.");
          return;
        case "resolved":
          setIsTyping(false);
          addSystemMessage("Our team marked this conversation as resolved. Thanks for your patience!");
          return;
        case "audio_error":
          updateMessage((m) => m.serverId === data.message_id, { audioPending: false });
          toast.error(data.message ?? "Couldn't generate the spoken reply");
          return;
      }

      setIsTyping(false);
      addMessage({
        role: "assistant",
        text: data.response ?? data.message ?? data.content ?? JSON.stringify(data),
        intent: data.intent,
        sentiment: data.sentiment,
        confidence: data.confidence,
        sources: Array.isArray(data.sources) ? data.sources : undefined,
        serverId: data.message_id,
        audioPending: Boolean(data.audio_pending),
        limited: data.simulated === true,
      });
    };

    ws.onerror = () => {
      if (wsRef.current !== ws) return;
      setStatus("error");
      setIsTyping(false);
    };

    ws.onclose = () => {
      if (wsRef.current !== ws) return;
      setStatus("disconnected");
      setIsTyping(false);
    };
  }

  function addMessage(msg: Omit<ChatMessage, "id" | "timestamp">): string {
    const id = `${Date.now()}-${Math.random()}`;
    setMessages((prev) => [...prev, { ...msg, id, timestamp: new Date() }]);
    return id;
  }

  function updateMessage(match: (m: ChatMessage) => boolean, patch: Partial<ChatMessage>) {
    setMessages((prev) => prev.map((m) => (match(m) ? { ...m, ...patch } : m)));
  }

  // ---------------------------------------------------------------- voice
  function chooseVoiceMode(mode: VoiceMode) {
    setVoiceMode(mode);
    voiceModeRef.current = mode;
    const firstChoice = voiceMode === null;
    setShowVoiceDialog(false);
    if (firstChoice) startRecording();   // the mic click that opened the dialog meant "record"
  }

  function handleMicClick() {
    if (recorder.recording) { sendRecording(); return; }
    if (!voiceModeRef.current) { setShowVoiceDialog(true); return; }
    startRecording();
  }

  async function startRecording() {
    try {
      await recorder.start();
    } catch {
      toast.error("Microphone access was blocked. Allow it in your browser to send voice messages.");
    }
  }

  async function sendRecording() {
    const blob = await recorder.stop();
    const ws = wsRef.current;
    if (!blob || !ws || ws.readyState !== WebSocket.OPEN) return;
    if (blob.size < 2000) { toast("That was too short. Hold on a little longer next time."); return; }

    pendingVoiceIdRef.current = addMessage({
      role: "user",
      text: "Transcribing…",
      transcribing: true,
      audioUrl: URL.createObjectURL(blob),
    });
    if (!humanAgentRef.current) setIsTyping(true);
    ws.send(JSON.stringify({
      type: "voice",
      audio: await blobToBase64(blob),
      mime: blob.type || "audio/webm",
      reply_mode: voiceModeRef.current === "sts" ? "voice" : "text",
    }));
  }

  function addSystemMessage(text: string) {
    addMessage({ role: "system", text });
  }

  const sendMessage = useCallback(() => {
    const text = input.trim();
    if (!text || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;

    addMessage({ role: "user", text });
    setInput("");
    if (!humanAgentRef.current) setIsTyping(true);

    wsRef.current.send(JSON.stringify({ message: text }));
    setTimeout(() => inputRef.current?.focus(), 0);
  }, [input]);

  function handleKey(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  }

  function handleEndChat() {
    wsRef.current?.close();
    clearUserSession();
    router.push("/user/login");
  }

  function handleReconnect() {
    if (session) connect(session.sessionId, session.name);
  }

  const STATUS_COLORS: Record<ConnectionStatus, string> = {
    connecting: "#f59e0b",
    connected: "#22c55e",
    disconnected: "#9ca3af",
    error: "#ef4444",
  };

  return (
    <div className="h-screen flex flex-col" style={{ background: "#f9fafb" }}>
      {/* Header */}
      <header className="bg-white border-b border-gray-200 px-4 py-3 flex items-center gap-3 flex-shrink-0 shadow-sm">
        <div className="w-9 h-9 rounded-full flex items-center justify-center text-white flex-shrink-0"
          style={{ background: "#f97316" }}>
          <svg viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5">
            <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z" />
          </svg>
        </div>
        <div className="flex-1">
          <div className="flex items-center gap-2">
            <p className="text-sm font-semibold text-gray-900">AURA Assistant</p>
            <span className="flex items-center gap-1 text-xs text-gray-500">
              <span className="w-2 h-2 rounded-full" style={{ background: STATUS_COLORS[status] }} />
              {status === "connected" ? "Online" : status}
            </span>
          </div>
          <p className="text-xs text-gray-500">
            {humanAgent ? `You're chatting with ${humanAgent} · Support team` : "AI Customer Service"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {(status === "disconnected" || status === "error") && (
            <button onClick={handleReconnect}
              className="text-xs px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 text-gray-600">
              Reconnect
            </button>
          )}
          <div className="text-right hidden sm:block">
            <p className="text-sm font-medium text-gray-800">{session?.name ?? "Guest"}</p>
          </div>
          <button onClick={handleEndChat}
            className="text-xs px-3 py-1.5 rounded-lg text-red-500 border border-red-200 hover:bg-red-50 transition-colors">
            End Chat
          </button>
        </div>
      </header>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-3">
        {/* Suggestions shown at top if no user messages yet */}
        {messages.filter((m) => m.role === "user").length === 0 && (
          <div className="flex flex-wrap gap-2 justify-center pt-4">
            {SUGGESTED.map((s) => (
              <button
                key={s}
                onClick={() => { setInput(s); inputRef.current?.focus(); }}
                className="px-3 py-2 text-sm bg-white border border-gray-200 rounded-xl hover:border-orange-300 hover:bg-orange-50 transition-colors text-gray-700 shadow-sm"
              >
                {s}
              </button>
            ))}
          </div>
        )}

        {messages.map((msg) => {
          if (msg.role === "system") {
            return (
              <div key={msg.id} className="flex justify-center">
                <span className="text-xs text-gray-400 bg-gray-100 px-3 py-1 rounded-full">{msg.text}</span>
              </div>
            );
          }

          const isUser = msg.role === "user";
          if (msg.role === "agent") {
            return (
              <div key={msg.id} className="flex justify-start gap-2">
                <div className="w-7 h-7 rounded-full flex-shrink-0 flex items-center justify-center text-white text-xs font-bold mt-5 bg-purple-600">
                  {msg.agentName?.[0]?.toUpperCase() ?? "A"}
                </div>
                <div className="max-w-sm lg:max-w-lg">
                  <p className="text-[11px] text-purple-700 font-medium mb-0.5">{msg.agentName} · Support team</p>
                  <div className="px-4 py-3 rounded-2xl rounded-bl-sm text-sm leading-relaxed whitespace-pre-line bg-purple-50 text-gray-800 border border-purple-100">
                    {msg.text}
                  </div>
                  <span className="text-xs text-gray-400">
                    {msg.timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </span>
                </div>
              </div>
            );
          }
          return (
            <div key={msg.id} className={`flex ${isUser ? "justify-end" : "justify-start"} gap-2`}>
              {!isUser && (
                <div className="w-7 h-7 rounded-full flex-shrink-0 flex items-center justify-center text-white mt-1"
                  style={{ background: "#f97316" }}>
                  <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
                    <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z" />
                  </svg>
                </div>
              )}
              <div className="max-w-sm lg:max-w-lg">
                <div
                  className={`px-4 py-3 rounded-2xl text-sm leading-relaxed ${isUser
                    ? "text-white rounded-br-sm whitespace-pre-line"
                    : "bg-white text-gray-800 rounded-bl-sm shadow-sm border border-gray-100"
                    }`}
                  style={isUser ? { background: "#f97316" } : undefined}
                >
                  {isUser ? (
                    <span className={`flex items-start gap-1.5 ${msg.transcribing ? "italic opacity-80" : ""}`}>
                      {msg.audioUrl && (
                        <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4 mt-0.5 flex-shrink-0" aria-label="Voice message">
                          <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2z" />
                        </svg>
                      )}
                      <span>{msg.text}</span>
                    </span>
                  ) : <ChatMarkdown text={msg.text} />}
                </div>
                {msg.audioUrl && (
                  <audio controls preload="metadata" src={msg.audioUrl} autoPlay={!isUser && msg.autoplay}
                    className={`mt-1.5 h-9 w-64 max-w-full ${isUser ? "ml-auto" : ""}`} />
                )}
                {!isUser && msg.limited && (
                  <p className="mt-1.5 text-[11px] text-amber-600">
                    Limited mode: AURA&apos;s AI model is starting up, so this is a basic answer. Try again in a few minutes.
                  </p>
                )}
                {!isUser && msg.audioPending && (
                  <p className="mt-1.5 text-[11px] text-gray-400 flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-orange-400 animate-pulse" />
                    Generating voice reply…
                  </p>
                )}
                {!isUser && msg.sources && msg.sources.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1 mt-1.5">
                    <span className="text-[11px] text-gray-400">Sources:</span>
                    {msg.sources.map((s) => (
                      <span key={s}
                        className="text-[11px] text-orange-700 bg-orange-50 border border-orange-100 px-2 py-0.5 rounded-full">
                        {s}
                      </span>
                    ))}
                  </div>
                )}
                <div className={`flex items-center gap-2 mt-1 ${isUser ? "justify-end" : "justify-start"}`}>
                  <span className="text-xs text-gray-400">
                    {msg.timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </span>
                  {msg.intent && (
                    <span className="text-xs bg-purple-100 text-purple-600 px-2 py-0.5 rounded-full">
                      {msg.intent}
                    </span>
                  )}
                  {msg.sentiment && (
                    <span className={`text-xs px-2 py-0.5 rounded-full ${msg.sentiment === "Positive" ? "bg-green-100 text-green-600" :
                        msg.sentiment === "Negative" ? "bg-red-100 text-red-600" :
                          "bg-blue-100 text-blue-600"
                      }`}>
                      {msg.sentiment}
                    </span>
                  )}
                </div>
              </div>
              {isUser && (
                <div className="w-7 h-7 rounded-full flex-shrink-0 flex items-center justify-center text-white text-xs font-bold mt-1"
                  style={{ background: "#9ca3af" }}>
                  {session?.name?.[0]?.toUpperCase() ?? "U"}
                </div>
              )}
            </div>
          );
        })}

        {/* Typing indicator */}
        {isTyping && (
          <div className="flex items-start gap-2">
            <div className="w-7 h-7 rounded-full flex-shrink-0 flex items-center justify-center text-white"
              style={{ background: "#f97316" }}>
              <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
                <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z" />
              </svg>
            </div>
            <div className="bg-white border border-gray-100 shadow-sm rounded-2xl rounded-bl-sm px-4 py-3">
              <div className="flex gap-1 items-center h-4">
                {[0, 1, 2].map((i) => (
                  <span
                    key={i}
                    className="w-2 h-2 rounded-full"
                    style={{
                      background: "#f97316",
                      animation: `bounce 1.2s ease-in-out ${i * 0.2}s infinite`,
                    }}
                  />
                ))}
              </div>
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="bg-white border-t border-gray-200 px-4 py-3 flex-shrink-0">
        {status !== "connected" && (
          <div className="text-center text-xs text-gray-400 mb-2">
            {status === "connecting" ? "Connecting to AURA…" : "Not connected. "}
            {(status === "disconnected" || status === "error") && (
              <button onClick={handleReconnect} className="text-orange-500 underline">Reconnect</button>
            )}
          </div>
        )}
        {voiceEnabled && voiceMode && !recorder.recording && (
          <div className="max-w-3xl mx-auto mb-2 flex justify-end">
            <button onClick={() => setShowVoiceDialog(true)}
              className="text-[11px] px-2.5 py-1 rounded-full border border-gray-200 text-gray-500 hover:border-orange-300 hover:text-orange-600 transition-colors">
              Voice replies: {voiceMode === "sts" ? "Speech to Speech" : "Speech to Text"} · change
            </button>
          </div>
        )}
        <div className="flex items-end gap-3 max-w-3xl mx-auto">
          {recorder.recording ? (
            <div className="flex-1 flex items-center gap-3 px-4 rounded-xl border border-red-200 bg-red-50"
              style={{ minHeight: 44 }} role="status" aria-live="polite">
              <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-pulse" />
              <span className="text-sm text-red-600 font-medium">Recording {formatSeconds(recorder.seconds)}</span>
              <span className="text-xs text-red-400 hidden sm:inline">
                max {formatSeconds(recorder.maxSeconds)} · tap the button to send
              </span>
              <button onClick={recorder.cancel} className="ml-auto text-xs text-gray-500 hover:text-gray-800 px-2 py-1">
                Cancel
              </button>
            </div>
          ) : (
          <textarea
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKey}
            placeholder="Type a message… (Enter to send, Shift+Enter for new line)"
            rows={1}
            disabled={status !== "connected"}
            className="flex-1 px-4 py-2.5 text-sm border border-gray-200 rounded-xl focus:outline-none focus:border-orange-400 focus:ring-2 focus:ring-orange-50 resize-none disabled:opacity-50 disabled:bg-gray-50 transition"
            style={{ minHeight: 44, maxHeight: 120 }}
          />
          )}
          {voiceEnabled && recorder.supported && (
            <button
              onClick={handleMicClick}
              disabled={status !== "connected" || (!recorder.recording && isTyping)}
              title={recorder.recording ? "Send voice message" : "Voice message"}
              aria-label={recorder.recording ? "Send voice message" : "Record a voice message"}
              className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 disabled:opacity-40 transition-colors ${recorder.recording
                ? "bg-red-500 hover:bg-red-600 text-white"
                : "border border-gray-200 text-orange-500 hover:bg-orange-50 hover:border-orange-300"}`}
            >
              {recorder.recording ? (
                <svg viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5"><path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" /></svg>
              ) : (
                <svg viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5">
                  <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2z" />
                </svg>
              )}
            </button>
          )}
          {!recorder.recording && (
          <button
            onClick={sendMessage}
            disabled={!input.trim() || status !== "connected"}
            className="w-10 h-10 rounded-xl flex items-center justify-center text-white flex-shrink-0 disabled:opacity-40 transition-colors"
            style={{ background: "#f97316" }}
            onMouseEnter={(e) => { if (!e.currentTarget.disabled) (e.currentTarget as HTMLElement).style.background = "#ea6c0a"; }}
            onMouseLeave={(e) => { (e.currentTarget as HTMLElement).style.background = "#f97316"; }}
          >
            <svg viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5">
              <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" />
            </svg>
          </button>
          )}
        </div>
        {showVoiceDialog && (
          <VoiceModeDialog current={voiceMode} onChoose={chooseVoiceMode} onClose={() => setShowVoiceDialog(false)} />
        )}
        <p className="text-center text-xs text-gray-400 mt-2">
          Powered by AURA AI • Conversations may be recorded for quality
        </p>
      </div>

      <style>{`
        @keyframes bounce {
          0%, 60%, 100% { transform: translateY(0); }
          30% { transform: translateY(-6px); }
        }
      `}</style>
    </div>
  );
}
