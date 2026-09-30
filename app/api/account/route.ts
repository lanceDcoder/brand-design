import { db } from "@/db";
import { accounts, auditLogs } from "@/db/schema";
import { ensureSeeded } from "@/lib/forex/service";
import { eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  await ensureSeeded();
  const [acct] = await db.select().from(accounts).limit(1);
  return NextResponse.json(acct);
}

export async function PUT(req: NextRequest) {
  await ensureSeeded();
  const body = await req.json();
  const [acct] = await db.select().from(accounts).limit(1);
  if (!acct) {
    return NextResponse.json({ error: "Account not found" }, { status: 404 });
  }

  const updates: Partial<typeof accounts.$inferInsert> = {
    updatedAt: new Date(),
  };

  if (typeof body.mt5Connected === "boolean") {
    updates.mt5Connected = body.mt5Connected;
  }
  if (typeof body.maxRiskPerTradePct === "number" && body.maxRiskPerTradePct > 0 && body.maxRiskPerTradePct <= 5) {
    updates.maxRiskPerTradePct = body.maxRiskPerTradePct;
  }
  if (typeof body.maxDailyLossPct === "number" && body.maxDailyLossPct > 0 && body.maxDailyLossPct <= 20) {
    updates.maxDailyLossPct = body.maxDailyLossPct;
  }
  if (typeof body.maxDrawdownPct === "number" && body.maxDrawdownPct > 0 && body.maxDrawdownPct <= 50) {
    updates.maxDrawdownPct = body.maxDrawdownPct;
  }
  if (typeof body.maxOpenPositions === "number" && body.maxOpenPositions >= 1 && body.maxOpenPositions <= 50) {
    updates.maxOpenPositions = body.maxOpenPositions;
  }
  if (typeof body.maxPositionsPerSymbol === "number" && body.maxPositionsPerSymbol >= 1) {
    updates.maxPositionsPerSymbol = body.maxPositionsPerSymbol;
  }
  if (typeof body.maxCurrencyExposurePct === "number" && body.maxCurrencyExposurePct >= 5) {
    updates.maxCurrencyExposurePct = body.maxCurrencyExposurePct;
  }
  if (typeof body.defaultMaxSpreadPips === "number" && body.defaultMaxSpreadPips >= 0.5) {
    updates.defaultMaxSpreadPips = body.defaultMaxSpreadPips;
  }

  if (body.environment) {
    const targetEnv = String(body.environment).toUpperCase();
    if (!["BACKTEST", "PAPER", "DEMO", "LIVE"].includes(targetEnv)) {
      return NextResponse.json({ error: "Invalid environment mode" }, { status: 400 });
    }
    if (targetEnv === "LIVE") {
      return NextResponse.json({ error: "This workspace uses simulated execution. Real broker connections are read-only at /; LIVE order execution is not implemented." }, { status: 403 });
    } else {
      updates.environment = targetEnv;
      if (targetEnv !== "LIVE") {
        updates.liveUnlocked = false;
        updates.broker = targetEnv === "PAPER" ? "Internal-Paper-Simulator" : "MetaQuotes-MT5-Demo";
      }
    }
  }

  await db.update(accounts).set(updates).where(eq(accounts.id, acct.id));
  await db.insert(auditLogs).values({
    category: "security",
    severity: updates.environment === "LIVE" ? "WARNING" : "INFO",
    subsystem: "AccountConfig",
    action: `Updated account & global risk configuration (Environment: ${updates.environment || acct.environment})`,
    environment: updates.environment || acct.environment,
  });

  const [updated] = await db.select().from(accounts).limit(1);
  return NextResponse.json(updated);
}
