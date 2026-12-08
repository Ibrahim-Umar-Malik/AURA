"use client";
/**
 * "Real users only" switch shared by every analytics page. When on, the backend excludes demo rows
 * (seeded store history, test chats) so the numbers shown come only from real visitors.
 */
import { useSyncExternalStore } from "react";

const KEY = "aura_real_only";
const listeners = new Set<() => void>();

function read(): boolean {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

function write(value: boolean) {
  try {
    localStorage.setItem(KEY, value ? "1" : "0");
  } catch { /* private mode: keep the in-memory value */ }
  listeners.forEach((l) => l());
}

export function useRealOnly(): [boolean, (v: boolean) => void] {
  const value = useSyncExternalStore(
    (cb) => { listeners.add(cb); return () => listeners.delete(cb); },
    read,
    () => false,
  );
  return [value, write];
}

export function RealOnlyToggle() {
  const [realOnly, setRealOnly] = useRealOnly();
  return (
    <label className="flex items-center gap-2 text-sm bg-white border border-gray-200 rounded-lg px-3 py-1.5 cursor-pointer select-none"
      title="Hide seeded demo data and test chats">
      <span className="relative inline-flex">
        <input type="checkbox" className="sr-only peer" checked={realOnly} onChange={(e) => setRealOnly(e.target.checked)} />
        <span className="w-8 h-4.5 rounded-full bg-gray-300 peer-checked:bg-green-500 transition-colors" />
        <span className="absolute top-0.5 left-0.5 w-3.5 h-3.5 rounded-full bg-white transition-transform peer-checked:translate-x-3.5" />
      </span>
      <span className={realOnly ? "text-green-700 font-medium" : "text-gray-600"}>Real users only</span>
    </label>
  );
}
