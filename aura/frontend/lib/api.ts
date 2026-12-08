import axios from "axios";
import { getAccessToken } from "./auth";

// Backend address: the build setting, replaced at startup by BackendGate when the backend runs behind a
// tunnel whose address is published in the database (see scripts/run_public_backend.py).
let BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001";
let WS_BASE = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8001";

export function setBackend(http: string, ws: string) {
  BASE_URL = http;
  WS_BASE = ws;
}

const apiClient = axios.create();

apiClient.interceptors.request.use((config) => {
  config.baseURL = BASE_URL;
  const token = getAccessToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Auth
export async function adminLogin(username: string, password: string) {
  const { data } = await apiClient.post("/api/auth/login", { username, password });
  return data;
}

export async function createAdminUser(username: string, password: string, role = "agent") {
  const { data } = await apiClient.post("/api/users/", { username, password, role });
  return data;
}

// Analytics
export async function getAnalytics(period = "daily", realOnly = false) {
  const { data } = await apiClient.get(`/api/analytics/?period=${period}&real_only=${realOnly}`);
  return data;
}

export async function getAnalyticsDetail(period = "weekly", realOnly = false) {
  const { data } = await apiClient.get(`/api/analytics/detail?period=${period}&real_only=${realOnly}`);
  return data;
}

// Conversations
export async function listConversationsSummary(status?: string, page = 1, pageSize = 20, realOnly = false, source?: string) {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize), real_only: String(realOnly) });
  if (status) params.set("status", status);
  if (source) params.set("source", source);
  const { data } = await apiClient.get(`/api/conversations/summary/list?${params}`);
  return data;
}

export async function getConversation(id: string) {
  const { data } = await apiClient.get(`/api/conversations/${id}`);
  return data;
}

export async function updateConversationStatus(id: string, status: string) {
  const { data } = await apiClient.patch(`/api/conversations/${id}`, { status });
  return data;
}

// Knowledge Base
export async function listDocuments() {
  const { data } = await apiClient.get("/api/knowledge/");
  return data;
}

export async function uploadDocument(title: string, category: string, file: File) {
  const form = new FormData();
  form.append("title", title);
  form.append("category", category);
  form.append("file", file);
  const { data } = await apiClient.post("/api/knowledge/", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function deleteDocument(docId: string) {
  const { data } = await apiClient.delete(`/api/knowledge/${docId}`);
  return data;
}

// Reports (downloaded through the authenticated client, then saved as a file)
async function download(path: string, fallbackName: string) {
  const res = await apiClient.get(path, { responseType: "blob" });
  const name = /filename="([^"]+)"/.exec(res.headers["content-disposition"] ?? "")?.[1] ?? fallbackName;
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export function downloadPdfReport(period = "monthly") {
  return download(`/api/reports/pdf?period=${period}`, "AURA_Report.pdf");
}

export function downloadCsvExport(status?: string) {
  return download(`/api/reports/csv${status ? `?status=${status}` : ""}`, "AURA_Conversations.csv");
}

// AURA Wear store
export async function getStoreOverview(days = 30, realOnly = false) {
  const { data } = await apiClient.get(`/api/store/overview?days=${days}&real_only=${realOnly}`);
  return data;
}

export async function listStoreOrders(opts: { status?: string; q?: string; realOnly?: boolean; page?: number }) {
  const params = new URLSearchParams({ page: String(opts.page ?? 1), real_only: String(!!opts.realOnly) });
  if (opts.status) params.set("status", opts.status);
  if (opts.q) params.set("q", opts.q);
  const { data } = await apiClient.get(`/api/store/orders?${params}`);
  return data;
}

export async function getStoreOrder(orderNumber: string) {
  const { data } = await apiClient.get(`/api/store/orders/${encodeURIComponent(orderNumber)}`);
  return data;
}

export async function updateStoreOrder(orderNumber: string, status: string) {
  const { data } = await apiClient.patch(`/api/store/orders/${encodeURIComponent(orderNumber)}`, { status });
  return data;
}

export async function listStoreReturns(realOnly = false) {
  const { data } = await apiClient.get(`/api/store/returns?real_only=${realOnly}`);
  return data;
}

export async function updateStoreReturn(returnNumber: string, status: string) {
  const { data } = await apiClient.patch(`/api/store/returns/${encodeURIComponent(returnNumber)}`, { status });
  return data;
}

export async function listAbandonedCarts(realOnly = false) {
  const { data } = await apiClient.get(`/api/store/carts/abandoned?real_only=${realOnly}`);
  return data;
}

export async function listLowStock() {
  const { data } = await apiClient.get(`/api/store/products/low-stock`);
  return data;
}

// WebSocket URL for chat
export function getChatWsUrl(sessionId: string, name?: string): string {
  const query = name ? `?name=${encodeURIComponent(name)}` : "";
  return `${WS_BASE}/ws/chat/${sessionId}${query}`;
}

/**
 * Open an admin WebSocket. The access token is sent as the first message rather than in the URL,
 * so it never lands in server access logs.
 */
export function openAdminSocket(path: string): WebSocket {
  const ws = new WebSocket(`${WS_BASE}${path}`);
  ws.addEventListener("open", () => ws.send(JSON.stringify({ token: getAccessToken() ?? "" })));
  return ws;
}

// Voice
/** Absolute URL for a backend path such as "/api/voice/audio/<id>" (for <audio src>). */
export function backendUrl(path: string): string {
  return `${BASE_URL}${path}`;
}

export async function getVoiceStatus(): Promise<{ enabled: boolean }> {
  const { data } = await apiClient.get("/api/voice/status");
  return data;
}

// Settings
export async function getSettings() {
  const { data } = await apiClient.get("/api/settings/");
  return data;
}

export async function saveSettings(payload: {
  confidence_threshold: number;
  memory_window: number;
}) {
  const { data } = await apiClient.put("/api/settings/", payload);
  return data;
}
