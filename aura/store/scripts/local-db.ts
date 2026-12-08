/**
 * Local development Postgres (real Postgres binaries via embedded-postgres; no Docker needed).
 *
 *   npm run db:local     starts Postgres on localhost:5433 (data in .localdb/), Ctrl+C to stop
 *
 * Production uses Neon: set DATABASE_URL to the Neon connection string instead.
 */
import EmbeddedPostgres from "embedded-postgres";
import path from "node:path";
import fs from "node:fs";

const dataDir = path.join(process.cwd(), ".localdb");
const pg = new EmbeddedPostgres({
  databaseDir: dataDir,
  user: "aura",
  password: "aura-local",
  port: 5433,
  persistent: true,
});

async function main() {
  if (!fs.existsSync(path.join(dataDir, "PG_VERSION"))) {
    console.log("Initialising local Postgres in .localdb/ ...");
    await pg.initialise();
  }
  await pg.start();
  try {
    await pg.createDatabase("aurawear");
    console.log("Created database 'aurawear'.");
  } catch {
    /* already exists */
  }
  console.log("Local Postgres ready: postgres://aura:aura-local@localhost:5433/aurawear");
  const stop = async () => {
    await pg.stop();
    process.exit(0);
  };
  process.on("SIGINT", stop);
  process.on("SIGTERM", stop);
  setInterval(() => {}, 1 << 30);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
