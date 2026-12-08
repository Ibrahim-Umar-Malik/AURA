import { SignJWT } from "jose";
import { cookies } from "next/headers";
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
  return Response.json({ token, name: customer?.name ?? null, signedIn: !!customer }, {
    headers: { "Cache-Control": "no-store" },
  });
}
