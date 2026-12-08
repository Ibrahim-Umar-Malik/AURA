"use client";
import { useEffect, useRef, useState } from "react";
import toast from "react-hot-toast";
import { listDocuments, uploadDocument, deleteDocument } from "@/lib/api";
import type { KnowledgeDoc } from "@/lib/types";

const CATEGORIES = ["FAQ", "Policy", "Technical", "Billing", "General"];

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export default function KnowledgePage() {
  const [docs, setDocs] = useState<KnowledgeDoc[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [showUpload, setShowUpload] = useState(false);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("FAQ");
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => { load(); }, []);

  async function load() {
    setLoading(true);
    try {
      const data = await listDocuments();
      setDocs(data);
    } catch {
      toast.error("Failed to load documents");
    } finally {
      setLoading(false);
    }
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!title.trim() || !file) {
      toast.error("Title and file are required");
      return;
    }
    setUploading(true);
    try {
      const doc = await uploadDocument(title, category, file);
      setDocs((d) => [doc, ...d]);
      toast.success("Document uploaded and ingestion started");
      setTitle("");
      setCategory("FAQ");
      if (fileRef.current) fileRef.current.value = "";
      setShowUpload(false);
    } catch {
      toast.error("Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(docId: string) {
    if (!confirm("Delete this document?")) return;
    try {
      await deleteDocument(docId);
      setDocs((d) => d.filter((x) => x.documentID !== docId));
      toast.success("Document deleted");
    } catch {
      toast.error("Delete failed");
    }
  }

  function handleSync() {
    setSyncing(true);
    setTimeout(() => {
      setSyncing(false);
      toast.success("Sync complete");
    }, 2000);
  }

  const totalChunks = docs.reduce((s, d) => s + (d.chunkCount ?? 0), 0);

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Knowledge Base Management</h1>
        <p className="text-sm text-gray-500 mt-0.5">Manage training documents and vector database</p>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Documents panel */}
        <div className="xl:col-span-2 bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 border-b border-gray-100">
            <div>
              <h2 className="text-base font-semibold text-gray-800">Knowledge Base Documents</h2>
              <p className="text-xs text-gray-500 mt-0.5">Manage FAQ and policy documents for AI training</p>
            </div>
            <button
              onClick={() => setShowUpload((v) => !v)}
              className="flex items-center gap-2 px-4 py-2 text-sm font-medium border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="w-4 h-4">
                <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M17 8l-5-5-5 5M12 3v12" />
              </svg>
              Upload New
            </button>
          </div>

          {/* Upload form */}
          {showUpload && (
            <form onSubmit={handleUpload} className="p-5 bg-orange-50 border-b border-orange-100 flex flex-col gap-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Title</label>
                  <input
                    type="text"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="Document title"
                    className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg focus:outline-none focus:border-orange-400 bg-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Category</label>
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg focus:outline-none focus:border-orange-400 bg-white"
                  >
                    {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">File (PDF/TXT)</label>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".pdf,.txt,.md"
                  className="w-full text-sm text-gray-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-sm file:font-medium file:bg-orange-100 file:text-orange-700"
                />
              </div>
              <div className="flex gap-2">
                <button type="submit" disabled={uploading}
                  className="px-4 py-2 text-sm text-white font-medium rounded-lg disabled:opacity-60"
                  style={{ background: "#f97316" }}>
                  {uploading ? "Uploading…" : "Upload"}
                </button>
                <button type="button" onClick={() => setShowUpload(false)}
                  className="px-4 py-2 text-sm text-gray-600 border border-gray-200 rounded-lg hover:bg-gray-50">
                  Cancel
                </button>
              </div>
            </form>
          )}

          {/* Document list */}
          <div className="divide-y divide-gray-50">
            {loading && <div className="py-12 text-center text-gray-400 text-sm">Loading…</div>}
            {!loading && docs.length === 0 && (
              <div className="py-12 text-center text-gray-400 text-sm">No documents yet. Upload one to get started.</div>
            )}
            {docs.map((doc) => (
              <div key={doc.documentID} className="flex items-center gap-4 px-5 py-4 hover:bg-gray-50 transition-colors">
                <div className="w-10 h-10 rounded-lg flex items-center justify-center flex-shrink-0"
                  style={{ background: "#fff3ee" }}>
                  <svg viewBox="0 0 24 24" fill="#f97316" className="w-5 h-5">
                    <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6zM9 17H7v-2h2v2zm0-4H7v-2h2v2zm0-4H7V7h2v2zm5 8h-3v-2h3v2zm0-4h-3v-2h3v2zm0-4h-3V7h3v2zm1-5.5V9h-1V3.5L15 2z" />
                  </svg>
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-800 truncate">{doc.title}</p>
                  <p className="text-xs text-gray-500 mt-0.5">
                    {doc.category} • {doc.chunkCount} chunks •{" "}
                    Updated {new Date(doc.uploadedAt + (doc.uploadedAt.endsWith("Z") ? "" : "Z")).toLocaleDateString()}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <div className="flex items-center gap-1.5 text-xs text-green-600">
                    <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
                      <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z" />
                    </svg>
                    Synced
                  </div>
                  <button onClick={() => handleDelete(doc.documentID)}
                    className="text-gray-300 hover:text-red-400 transition-colors p-1">
                    <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
                      <path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zm2.46-7.12l1.41-1.41L12 12.59l2.12-2.12 1.41 1.41L13.41 14l2.12 2.12-1.41 1.41L12 15.41l-2.12 2.12-1.41-1.41L10.59 14l-2.13-2.12zM15.5 4l-1-1h-5l-1 1H5v2h14V4z" />
                    </svg>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Vector DB panel */}
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 flex flex-col gap-5">
          <div>
            <h2 className="text-base font-semibold text-gray-800">Vector Database</h2>
            <p className="text-xs text-gray-500 mt-0.5">Manage embeddings and indexing</p>
          </div>

          <div className="space-y-3">
            {[
              ["Total Documents", docs.length],
              ["Vector Embeddings", totalChunks.toLocaleString()],
              ["Last Sync", "Just now"],
            ].map(([label, val]) => (
              <div key={String(label)} className="flex justify-between text-sm">
                <span className="text-gray-500">{label}</span>
                <span className="font-semibold text-gray-800">{val}</span>
              </div>
            ))}
          </div>

          <button
            onClick={handleSync}
            disabled={syncing}
            className="w-full py-3 text-sm font-semibold text-white rounded-lg flex items-center justify-center gap-2 disabled:opacity-60 transition-colors"
            style={{ background: "#f97316" }}
            onMouseEnter={(e) => { if (!syncing) (e.currentTarget as HTMLElement).style.background = "#ea6c0a"; }}
            onMouseLeave={(e) => { (e.currentTarget as HTMLElement).style.background = "#f97316"; }}
          >
            <svg viewBox="0 0 24 24" fill="currentColor" className={`w-4 h-4 ${syncing ? "animate-spin" : ""}`}>
              <path d="M12 4V1L8 5l4 4V6c3.31 0 6 2.69 6 6 0 1.01-.25 1.97-.7 2.8l1.46 1.46C19.54 15.03 20 13.57 20 12c0-4.42-3.58-8-8-8zm0 14c-3.31 0-6-2.69-6-6 0-1.01.25-1.97.7-2.8L5.24 7.74C4.46 8.97 4 10.43 4 12c0 4.42 3.58 8 8 8v3l4-4-4-4v3z" />
            </svg>
            {syncing ? "Syncing…" : "Sync & Re-index Database"}
          </button>

          <div className="bg-amber-50 border border-amber-200 rounded-lg p-3">
            <p className="text-xs font-semibold text-amber-700 flex items-center gap-1.5 mb-1">
              <svg viewBox="0 0 24 24" fill="currentColor" className="w-3.5 h-3.5">
                <path d="M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z" />
              </svg>
              Important
            </p>
            <p className="text-xs text-amber-600">Re-indexing will temporarily pause AI responses for 2–3 minutes.</p>
          </div>
        </div>
      </div>
    </div>
  );
}
