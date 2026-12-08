"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Image from "next/image";
import toast from "react-hot-toast";
import { saveUserSession } from "@/lib/auth";

export default function UserLogin() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) { toast.error("Please enter your name"); return; }

    setLoading(true);
    const sessionId = `sess_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    saveUserSession(sessionId, name.trim());
    toast.success(`Welcome, ${name.trim()}!`);
    router.push("/user/chat");
  }

  return (
    <div className="min-h-screen flex items-center justify-center" style={{ background: "#f9fafb" }}>
      <div className="w-full max-w-md">
        {/* Hero */}
        <div className="text-center mb-8">
          <div className="flex justify-center mb-3">
            <Image src="/logo.png" alt="AURA" width={80} height={80} className="rounded-2xl" priority />
          </div>
          <p className="text-gray-500 mt-1">AI-Powered Customer Service</p>
        </div>

        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-8">
          <h2 className="text-xl font-semibold text-gray-800 mb-1">Start a Conversation</h2>
          <p className="text-sm text-gray-500 mb-6">Tell us your name to get started with our AI assistant</p>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">Your Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Enter your name"
                className="w-full px-4 py-2.5 text-sm border border-gray-200 rounded-lg focus:outline-none focus:border-orange-400 focus:ring-2 focus:ring-orange-50 transition"
                autoFocus
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">
                Email <span className="text-gray-400 font-normal">(optional)</span>
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="your@email.com"
                className="w-full px-4 py-2.5 text-sm border border-gray-200 rounded-lg focus:outline-none focus:border-orange-400 focus:ring-2 focus:ring-orange-50 transition"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3 text-sm font-semibold text-white rounded-lg transition-colors disabled:opacity-60 mt-2 flex items-center justify-center gap-2"
              style={{ background: "#f97316" }}
              onMouseEnter={(e) => { if (!loading) (e.currentTarget as HTMLElement).style.background = "#ea6c0a"; }}
              onMouseLeave={(e) => { (e.currentTarget as HTMLElement).style.background = "#f97316"; }}
            >
              <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
                <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z" />
              </svg>
              Start Chatting
            </button>
          </form>

          {/* Features */}
          <div className="mt-6 pt-6 border-t border-gray-100 grid grid-cols-3 gap-3">
            {[
              { icon: "⚡", label: "Instant replies" },
              { icon: "🔒", label: "Private & secure" },
              { icon: "🤖", label: "AI-powered" },
            ].map(({ icon, label }) => (
              <div key={label} className="text-center">
                <div className="text-lg mb-1">{icon}</div>
                <p className="text-xs text-gray-500">{label}</p>
              </div>
            ))}
          </div>
        </div>

        <p className="text-center text-sm text-gray-400 mt-6">
          Admin?{" "}
          <Link href="/admin/login" className="text-orange-500 hover:underline">
            Sign in to dashboard
          </Link>
        </p>
      </div>
    </div>
  );
}
