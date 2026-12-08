import postgres from "postgres";

export const dynamic = "force-dynamic";

/** Current AURA backend address, published in the database by scripts/run_public_backend.py. */
export async function GET() {
  const fallback = { http: process.env.NEXT_PUBLIC_API_URL ?? null, ws: process.env.NEXT_PUBLIC_WS_URL ?? null, online: true };
  if (!process.env.DATABASE_URL) return Response.json(fallback);
  const sql = postgres(process.env.DATABASE_URL, { max: 1, prepare: false });
  try {
    const rows = await sql`select value from public.app_setting where key = 'public_backend_url'`;
    const v = rows[0] ? JSON.parse(rows[0].value as string) : null;
    if (v?.http) {
      // The address stays published if the PC shut down without cleaning up; check it really answers.
      const up = await reachable(v.http);
      return Response.json({ http: v.http, ws: v.ws, online: up, since: v.since ?? null });
    }
    if (rows[0]) return Response.json({ http: null, ws: null, online: false });
    return Response.json(fallback);
  } catch {
    return Response.json(fallback);
  } finally {
    await sql.end({ timeout: 2 });
  }
}

async function reachable(base: string): Promise<boolean> {
  try {
    const r = await fetch(`${base}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    return r.ok;
  } catch {
    return false;
  }
}
