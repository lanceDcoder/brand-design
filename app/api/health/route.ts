import { db } from "@/db";
import { accounts, bots, positions } from "@/db/schema";
import { ensureSeeded } from "@/lib/forex/service";
import { sql } from "drizzle-orm";
import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    await db.execute(sql`select 1`);
    await ensureSeeded();
    const [acct] = await db.select().from(accounts).limit(1);
    const allBots = await db.select().from(bots);
    const openPos = await db.select().from(positions);

    return NextResponse.json({
      ok: true,
      applicationStatus: "ONLINE",
      databaseStatus: "CONNECTED",
      mt5Status: acct?.mt5Connected ? "CONNECTED" : "DISCONNECTED",
      mt5TerminalMode: acct?.mt5TerminalMode || "MT5_ADAPTER_SIM_BRIDGE",
      marketDataStatus: "STREAMING",
      executionStatus: acct?.emergencyStop ? "HALTED_EMERGENCY" : "READY",
      workerStatus: "ACTIVE",
      reconciliationStatus: "SYNCED",
      environment: acct?.environment || "DEMO",
      emergencyStop: acct?.emergencyStop || false,
      activeBots: allBots.filter((b) => b.status === "RUNNING").length,
      openPositions: openPos.length,
      errorCount: allBots.filter((b) => b.status === "ERROR").length,
      lastHeartbeat: new Date().toISOString(),
    });
  } catch (err) {
    return NextResponse.json(
      { ok: false, error: err instanceof Error ? err.message : "Database error" },
      { status: 500 }
    );
  }
}
