"use client";
import { useState, useEffect } from "react";
import toast from "react-hot-toast";
import { createAdminUser } from "@/lib/api";
import { backendUrl, getSettings, saveSettings } from "@/lib/api";

export default function SettingsPage() {
  const [threshold, setThreshold] = useState(0.3);
  const [memoryWindow, setMemoryWindow] = useState(10);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getSettings()
      .then((data) => {
        setThreshold(data.confidence_threshold ?? 0.3);
        setMemoryWindow(data.memory_window ?? 10);
      })
      .catch(() => {
        // Backend not available — use defaults silently
      })
      .finally(() => setLoading(false));
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await saveSettings({
        confidence_threshold: threshold,
        memory_window: memoryWindow,
      });
      toast.success("Settings saved and applied");
    } catch {
      toast.error("Failed to save settings");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="max-w-2xl mx-auto pt-20 text-center text-gray-400">Loading settings…</div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Settings</h1>
        <p className="text-sm text-gray-500 mt-0.5">Tune how AURA's AI pipeline behaves</p>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
        <h2 className="text-base font-semibold text-gray-800 mb-5">System Settings</h2>

        <form onSubmit={handleSave} className="space-y-6">
          {/* AI Confidence Threshold */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              AI Confidence Threshold
            </label>
            <input
              type="range"
              min={0}
              max={1}
              step={0.01}
              value={threshold}
              onChange={(e) => setThreshold(parseFloat(e.target.value))}
              className="w-full h-2 rounded-full appearance-none cursor-pointer"
              style={{
                background: `linear-gradient(to right, #f97316 0%, #f97316 ${threshold * 100}%, #e5e7eb ${threshold * 100}%, #e5e7eb 100%)`,
                accentColor: "#f97316",
              }}
            />
            <div className="flex justify-between mt-1">
              <span className="text-xs text-gray-400">0.0</span>
              <span className="text-xs font-medium text-orange-500">{threshold.toFixed(2)}</span>
              <span className="text-xs text-gray-400">1.0</span>
            </div>
            <p className="text-xs text-gray-400 mt-1">Below this intent confidence, AURA asks a clarifying question instead of answering</p>
          </div>

          {/* Memory Window */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Memory Window (messages)
            </label>
            <input
              type="number"
              value={memoryWindow}
              onChange={(e) => setMemoryWindow(parseInt(e.target.value) || 1)}
              min={1}
              max={50}
              className="w-full px-4 py-2.5 text-sm border border-gray-200 rounded-lg focus:outline-none focus:border-orange-400 focus:ring-2 focus:ring-orange-50 transition"
            />
            <p className="text-xs text-gray-400 mt-1">Number of prior messages retained in context window</p>
          </div>

          <button
            type="submit"
            disabled={saving}
            className="px-6 py-2.5 text-sm font-semibold text-white rounded-lg disabled:opacity-60 transition-colors"
            style={{ background: "#f97316" }}
            onMouseEnter={(e) => { if (!saving) (e.currentTarget as HTMLElement).style.background = "#ea6c0a"; }}
            onMouseLeave={(e) => { (e.currentTarget as HTMLElement).style.background = "#f97316"; }}
          >
            {saving ? "Saving…" : "Save Settings"}
          </button>
        </form>
      </div>

      <TeamMemberForm />

      {/* API Info */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
        <h2 className="text-base font-semibold text-gray-800 mb-4">API Information</h2>
        <div className="space-y-3">
          {[
            ["Backend URL", backendUrl("")],
            ["API Docs", backendUrl("/docs")],
            ["Health Check", backendUrl("/api/health")],
          ].map(([label, val]) => (
            <div key={label} className="flex items-center justify-between text-sm">
              <span className="text-gray-500">{label}</span>
              <a href={val} target="_blank" rel="noreferrer"
                className="font-mono text-xs text-orange-500 hover:underline">
                {val}
              </a>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/** Admins add team members here (the API only lets signed-in admins create accounts). */
function TeamMemberForm() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("Agent");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < 8) { toast.error("Use at least 8 characters for the password"); return; }
    setBusy(true);
    try {
      await createAdminUser(username.trim(), password, role);
      toast.success(`${username.trim()} can now sign in as ${role}`);
      setUsername(""); setPassword("");
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number; data?: { detail?: string } } })?.response;
      toast.error(status?.status === 403 ? "Only admins can add team members" : status?.data?.detail ?? "Could not add the team member");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <h2 className="text-base font-semibold text-gray-800 mb-1">Team members</h2>
      <p className="text-xs text-gray-500 mb-4">Agents can monitor chats and take them over; admins can also change settings and add people.</p>
      <form onSubmit={submit} className="grid sm:grid-cols-[1fr_1fr_auto_auto] gap-3 items-end">
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Username</span>
          <input value={username} onChange={(e) => setUsername(e.target.value)} required
            className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:border-orange-400" />
        </label>
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Password</span>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8}
            className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:border-orange-400" />
        </label>
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Role</span>
          <select value={role} onChange={(e) => setRole(e.target.value)} className="px-3 py-2 border border-gray-200 rounded-lg text-sm">
            <option>Agent</option><option>Admin</option>
          </select>
        </label>
        <button disabled={busy} className="px-4 py-2 rounded-lg text-white text-sm font-medium disabled:opacity-50" style={{ background: "#f97316" }}>
          {busy ? "Adding…" : "Add"}
        </button>
      </form>
    </div>
  );
}
