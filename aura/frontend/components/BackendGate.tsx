"use client";
import { useEffect, useState } from "react";
import { setBackend } from "@/lib/api";

/** Resolves the live backend address before the app talks to it; says so plainly when AURA is offline. */
export default function BackendGate({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<"loading" | "ready" | "offline">("loading");

  useEffect(() => {
    fetch("/api/backend-url", { cache: "no-store" })
      .then((r) => r.json())
      .then((d) => {
        if (d.online === false) { setState("offline"); return; }
        if (d.http) setBackend(d.http, d.ws);
        setState("ready");
      })
      .catch(() => setState("ready"));   // fall back to the build settings
  }, []);

  if (state === "loading") return <div className="min-h-screen flex items-center justify-center text-sm text-gray-400">Connecting to AURA…</div>;
  if (state === "offline") {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 text-center">
        <div>
          <p className="text-lg font-semibold text-gray-900">AURA is offline right now</p>
          <p className="text-sm text-gray-500 mt-2">The AURA server isn&apos;t running. Start it with <code>python scripts/run_public_backend.py</code> and reload this page.</p>
        </div>
      </div>
    );
  }
  return <>{children}</>;
}
