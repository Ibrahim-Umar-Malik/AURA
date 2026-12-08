import { drizzle } from "drizzle-orm/postgres-js";
import postgres from "postgres";
import * as schema from "./schema";

// One client per server process (and per hot reload in dev).
const globalForDb = globalThis as unknown as { sql?: ReturnType<typeof postgres> };

const url = process.env.DATABASE_URL;
if (!url) throw new Error("DATABASE_URL is not set (see .env.example)");

export const client =
  globalForDb.sql ??
  postgres(url, {
    max: process.env.NODE_ENV === "production" ? 5 : 10,
    prepare: false, // required for Neon's pooled (pgbouncer) connection string
  });
if (process.env.NODE_ENV !== "production") globalForDb.sql = client;

export const db = drizzle(client, { schema, casing: "snake_case" });
export * from "./schema";
