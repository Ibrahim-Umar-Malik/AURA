"use client";

export type VoiceMode = "stt" | "sts";

const OPTIONS: { mode: VoiceMode; title: string; body: string; icon: React.ReactNode }[] = [
  {
    mode: "stt",
    title: "Speech to Text",
    body: "Talk to AURA and read the reply in the chat.",
    icon: (
      <svg viewBox="0 0 24 24" fill="currentColor" className="w-6 h-6">
        <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zM7 9h10v2H7V9zm6 5H7v-2h6v2zm4-6H7V6h10v2z" />
      </svg>
    ),
  },
  {
    mode: "sts",
    title: "Speech to Speech",
    body: "Talk to AURA and hear the reply spoken aloud (the text is shown too).",
    icon: (
      <svg viewBox="0 0 24 24" fill="currentColor" className="w-6 h-6">
        <path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 7.97v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z" />
      </svg>
    ),
  },
];

export default function VoiceModeDialog({
  current,
  onChoose,
  onClose,
}: {
  current: VoiceMode | null;
  onChoose: (mode: VoiceMode) => void;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 p-4"
      onClick={onClose} role="dialog" aria-modal="true" aria-labelledby="voice-mode-title">
      <div className="w-full max-w-md bg-white rounded-2xl shadow-xl p-5" onClick={(e) => e.stopPropagation()}>
        <h2 id="voice-mode-title" className="text-base font-semibold text-gray-900">How should AURA reply?</h2>
        <p className="text-sm text-gray-500 mt-1">You can change this anytime from the chat bar.</p>
        <div className="mt-4 space-y-3">
          {OPTIONS.map((o) => (
            <button key={o.mode} onClick={() => onChoose(o.mode)}
              className={`w-full flex items-start gap-3 text-left p-4 rounded-xl border transition-colors hover:border-orange-300 hover:bg-orange-50 ${current === o.mode ? "border-orange-400 bg-orange-50" : "border-gray-200"}`}>
              <span className="w-10 h-10 rounded-full flex items-center justify-center text-white flex-shrink-0"
                style={{ background: "#f97316" }}>
                {o.icon}
              </span>
              <span>
                <span className="block text-sm font-semibold text-gray-900">{o.title}</span>
                <span className="block text-sm text-gray-500 mt-0.5">{o.body}</span>
              </span>
            </button>
          ))}
        </div>
        <button onClick={onClose} className="mt-4 w-full text-sm text-gray-500 hover:text-gray-700 py-2">
          Cancel
        </button>
      </div>
    </div>
  );
}
