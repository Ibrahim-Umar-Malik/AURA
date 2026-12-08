const TOKEN_KEY = "aura_access_token";

export function saveToken(accessToken: string) {
  if (typeof window === "undefined") return;
  localStorage.setItem(TOKEN_KEY, accessToken);
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

/** Username of the signed-in admin, read from the token's "sub" claim (display only). */
export function getAdminUsername(): string | null {
  const token = getAccessToken();
  if (!token) return null;
  try {
    return JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).sub ?? null;
  } catch {
    return null;
  }
}

export function clearTokens() {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  // keys written by older versions
  localStorage.removeItem("aura_refresh_token");
  localStorage.removeItem("aura_role");
}

export function isLoggedIn(): boolean {
  return !!getAccessToken();
}

// Customer session stored separately (no JWT — just a session ID)
const SESSION_KEY = "aura_session_id";
const USER_NAME_KEY = "aura_user_name";

export function saveUserSession(sessionId: string, name: string) {
  if (typeof window === "undefined") return;
  localStorage.setItem(SESSION_KEY, sessionId);
  localStorage.setItem(USER_NAME_KEY, name);
}

export function getUserSession(): { sessionId: string; name: string } | null {
  if (typeof window === "undefined") return null;
  const sessionId = localStorage.getItem(SESSION_KEY);
  const name = localStorage.getItem(USER_NAME_KEY);
  if (!sessionId || !name) return null;
  return { sessionId, name };
}

export function clearUserSession() {
  if (typeof window === "undefined") return;
  localStorage.removeItem(SESSION_KEY);
  localStorage.removeItem(USER_NAME_KEY);
}
