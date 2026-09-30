import { db } from "@/db";
import { accounts, auditLogs, bots, riskEvents } from "@/db/schema";
import { ensureSeeded } from "@/lib/forex/service";
import { eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  await ensureSeeded();
  const body = await req.json().catch(() => ({}));
  const confirmation = String(body.confirmation || "");

  if (confirmation !== "CONFIRM_RESET_EMERGENCY_STOP") {
    return NextResponse.json(
      {
        error:
          "Invalid confirmation code. Type 'CONFIRM_RESET_EMERGENCY_STOP' to reset Emergency Stop.",
      },
      { status: 400 }
    );
  }

  const [acct] = await db.select().from(accounts).limit(1);
  if (acct) {
    await db
      .update(accounts)
      .set({
        emergencyStop: false,
        drawdownLocked: false,
        dailyLossHalted: false,
        updatedAt: new Date(),
      })
      .where(eq(accounts.id, acct.id));
  }

  // Transition bots from EMERGENCY_STOP to PAUSED (never auto-resume without explicit start)
  const allBots = await db.select().from(bots);
  for (const b of allBots) {
    if (b.status === "EMERGENCY_STOP") {
      await db
        .update(bots)
        .set({ status: "PAUSED", updatedAt: new Date() })
        .where(eq(bots.id, b.id));
    }
  }

  await db.insert(riskEvents).values({
    botId: null,
    botName: "GLOBAL",
    symbol: "ALL",
    ruleName: "EMERGENCY_STOP_RESET",
    decision: "APPROVED",
    severity: "INFO",
    reason: "Operator reset Global Emergency Stop. Bots moved to PAUSED state for safe verification.",
  });

  await db.insert(auditLogs).values({
    category: "security",
    severity: "INFO",
    subsystem: "EmergencyStopController",
    action: "Global Emergency Stop reset by operator confirmation",
    environment: acct?.environment || "DEMO",
  });

  return NextResponse.json({ emergencyStop: false, botsState: "PAUSED" });
}
