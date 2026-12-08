import { SignJWT } from "jose";
import { cookies } from "next/headers";
import { client } from "@/db";
import { currentCustomer } from "@/lib/session";
import { findCart } from "@/lib/store";

/**
 * Short-lived token for the AURA chat widget. Signed with AURA_LINK_SECRET (shared with the AURA
 * backend), it tells AURA which signed-in customer and cart it is talking to, so AURA can look up
 * that customer's own orders and nobody else's. Guests get a token without a customer id.
 */
export async function GET() {
  const [customer, cart] = await Promise.all([currentCustomer(), findCart()]);
  const vid = (await cookies()).get("aw_vid")?.value ?? null;
  const claims: Record<string, unknown> = { name: customer?.name ?? null, cart: cart?.id ?? null, vid };
  const builder = new SignJWT(claims).setProtectedHeader({ alg: "HS256" }).setIssuedAt().setExpirationTime("6h")
    .setIssuer("aura-wear-store").setAudience("aura");
  if (customer) builder.setSubject(customer.id);
  const token = await builder.sign(new TextEncoder().encode(process.env.AURA_LINK_SECRET));
  return Response.json({ token, name: customer?.name ?? null, signedIn: !!customer, ...(await backendAddress()) }, {
    headers: { "Cache-Control": "no-store" },
  });
}

/**
 * Where the AURA backend is right now. When it runs on the project PC behind a Cloudflare tunnel,
 * scripts/run_public_backend.py publishes the tunnel address in the database (app_setting); otherwise
 * the NEXT_PUBLIC_AURA_* build settings are used.
 */
async function backendAddress(): Promise<{ api?: string; ws?: string; online: boolean }> {
  try {
    const rows = await client`select value from public.app_setting where key = 'public_backend_url'`;
    const v = rows[0] ? JSON.parse(rows[0].value as string) : null;
    if (v?.http) return { api: v.http, ws: v.ws, online: true };
    if (rows[0]) return { online: false };     // published but cleared: the backend PC is off
  } catch { /* table not there yet: fall back to the build settings */ }
  return { api: process.env.NEXT_PUBLIC_AURA_API_URL, ws: process.env.NEXT_PUBLIC_AURA_WS_URL, online: true };
}
