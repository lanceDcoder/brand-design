import { db } from "@/db";
import { accounts, auditLogs, bots, positions, riskEvents } from "@/db/schema";
import { closePositionById, ensureSeeded } from "@/lib/forex/service";
import { eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  await ensureSeeded();
  const body = await req.json().catch(() => ({}));
  const reason = String(body.reason || "Operator activated Global Emergency Stop");
  const closeAllPositions = Boolean(body.closeAllPositions ?? false);

  const [acct] = await db.select().from(accounts).limit(1);
  if (acct) {
    await db
      .update(accounts)
      .set({ emergencyStop: true, liveUnlocked: false, updatedAt: new Date() })
      .where(eq(accounts.id, acct.id));
  }

  // Pause / Emergency-stop all bots
  const allBots = await db.select().from(bots);
  for (const b of allBots) {
    if (["RUNNING", "STARTING", "PAUSED"].includes(b.status)) {
      await db
        .update(bots)
        .set({ status: "EMERGENCY_STOP", updatedAt: new Date() })
        .where(eq(bots.id, b.id));
    }
  }

  let closedCount = 0;
  if (closeAllPositions) {
    const openPos = await db.select().from(positions);
    for (const p of openPos) {
      await closePositionById(p.id, "Emergency Stop Liquidated");
      closedCount++;
    }
  }

  await db.insert(riskEvents).values({
    botId: null,
    botName: "GLOBAL",
    symbol: "ALL",
    ruleName: "EMERGENCY_STOP_ACTIVATED",
    decision: "HALTED",
    severity: "EMERGENCY",
    reason: `${reason}${closeAllPositions ? ` (${closedCount} open positions liquidated)` : ""}`,
  });

  await db.insert(auditLogs).values({
    category: "security",
    severity: "CRITICAL",
    subsystem: "EmergencyStopController",
    action: `GLOBAL EMERGENCY STOP ACTIVATED: ${reason}`,
    environment: acct?.environment || "DEMO",
  });

  return NextResponse.json({
    emergencyStop: true,
    reason,
    closedPositionsCount: closedCount,
  });
}
