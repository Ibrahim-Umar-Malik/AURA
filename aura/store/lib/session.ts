import "server-only";
import { cookies } from "next/headers";
import { SignJWT, jwtVerify } from "jose";
import { eq } from "drizzle-orm";
import { cache } from "react";
import { customers, db } from "@/db";

const COOKIE = "aw_session";
const MAX_AGE = 60 * 60 * 24 * 30; // 30 days
const key = () => new TextEncoder().encode(process.env.STORE_SESSION_SECRET);

export type Customer = typeof customers.$inferSelect;

export async function startSession(customerId: string) {
  const token = await new SignJWT({ sub: customerId })
    .setProtectedHeader({ alg: "HS256" })
    .setIssuedAt()
    .setExpirationTime(`${MAX_AGE}s`)
    .sign(key());
  (await cookies()).set(COOKIE, token, {
    httpOnly: true, sameSite: "lax", secure: process.env.NODE_ENV === "production", path: "/", maxAge: MAX_AGE,
  });
}

export async function endSession() {
  (await cookies()).delete(COOKIE);
}

/** The signed-in customer, or null. Cached per request. */
export const currentCustomer = cache(async (): Promise<Customer | null> => {
  const token = (await cookies()).get(COOKIE)?.value;
  if (!token) return null;
  try {
    const { payload } = await jwtVerify(token, key());
    if (!payload.sub) return null;
    const [c] = await db.select().from(customers).where(eq(customers.id, payload.sub));
    return c ?? null;
  } catch {
    return null;
  }
});

/** Anonymous visitor id (set by proxy.ts) used for funnel analytics. */
export async function visitorId(): Promise<string> {
  return (await cookies()).get("aw_vid")?.value ?? "unknown";
}
