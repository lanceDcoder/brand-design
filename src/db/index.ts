import { drizzle } from "drizzle-orm/node-postgres";
import { Pool } from "pg";

const databaseUrl = process.env.DATABASE_URL;

const globalForDb = globalThis as typeof globalThis & {
  __arenaNextJsPostgresqlPool?: Pool;
};

export const pool =
  globalForDb.__arenaNextJsPostgresqlPool ??
  new Pool({
    connectionString: databaseUrl,
  });

if (process.env.NODE_ENV !== "production") {
  globalForDb.__arenaNextJsPostgresqlPool = pool;
}

// Live broker routes do not use PostgreSQL. Validate configuration only when
// the simulation workspace accesses its database, not while Next builds routes.
export const db = new Proxy(drizzle(pool), {
  get(target, property, receiver) {
    if (!databaseUrl) throw new Error("DATABASE_URL is required for the simulation workspace");
    const value = Reflect.get(target, property, receiver);
    return typeof value === "function" ? value.bind(target) : value;
  },
});
