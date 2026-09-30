import { db } from "@/db";
import { accounts, auditLogs, bots, symbols } from "@/db/schema";
import { resolveCanonicalSymbol, STRATEGY_CATALOG } from "@/lib/forex/engine";
import { ensureSeeded } from "@/lib/forex/service";
import { eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

const VALID_TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];

export async function GET() {
  await ensureSeeded();
  const rows = await db.select().from(bots);
  return NextResponse.json({ bots: rows });
}

export async function POST(req: NextRequest) {
  await ensureSeeded();
  const body = await req.json();

  const name = String(body.name || "").trim();
  const strategyCode = String(body.strategy || "").toUpperCase().trim();
  const rawSymbol = String(body.symbol || "").trim();
  const timeframe = String(body.timeframe || "H1").toUpperCase().trim();
  const environment = String(body.environment || "DEMO").toUpperCase().trim();
  const riskPerTradePct = Number(body.riskPerTradePct ?? 0.5);
  const maxPositions = Number(body.maxPositions ?? 2);
  const maxDailyLossPct = Number(body.maxDailyLossPct ?? 2.0);
  const maxSpreadPips = Number(body.maxSpreadPips ?? 2.0);
  const allowedSessions = Array.isArray(body.allowedSessions) ? body.allowedSessions : ["ALL"];

  if (!name) {
    return NextResponse.json({ error: "Bot name is required" }, { status: 400 });
  }

  const stratDef = STRATEGY_CATALOG.find((s) => s.id === strategyCode);
  if (!stratDef) {
    return NextResponse.json({ error: `Invalid strategy: ${strategyCode}` }, { status: 400 });
  }

  if (!VALID_TIMEFRAMES.includes(timeframe)) {
    return NextResponse.json({ error: `Invalid timeframe: ${timeframe}` }, { status: 400 });
  }

  if (riskPerTradePct <= 0 || riskPerTradePct > 5.0) {
    return NextResponse.json(
      { error: "Risk per trade must be between 0.05% and 5.0%" },
      { status: 400 }
    );
  }

  const canonical = resolveCanonicalSymbol(rawSymbol);
  const [symRow] = await db
    .select()
    .from(symbols)
    .where(eq(symbols.canonicalSymbol, canonical))
    .limit(1);

  if (!symRow) {
    return NextResponse.json({ error: `Unsupported Forex symbol: ${rawSymbol}` }, { status: 400 });
  }

  const [acct] = await db.select().from(accounts).limit(1);
  if (environment === "LIVE" && !acct?.liveUnlocked) {
    return NextResponse.json(
      {
        error:
          "LIVE trading is disabled by default. Cannot create a LIVE bot until LIVE safeguards are unlocked.",
      },
      { status: 403 }
    );
  }

  // Validate strategy parameters
  const mergedConfig = { ...stratDef.configuration, ...(body.configuration || {}) };
  if (
    strategyCode === "TREND_FOLLOWING" &&
    Number(mergedConfig.fast_ema) >= Number(mergedConfig.slow_ema)
  ) {
    return NextResponse.json(
      { error: "Invalid Trend Following config: fast_ema must be less than slow_ema" },
      { status: 400 }
    );
  }

  const botId = `BOT-${canonical}-${Date.now().toString(36).toUpperCase().slice(-4)}`;
  const startImmediately = Boolean(body.startImmediately ?? false);

  await db.insert(bots).values({
    id: botId,
    name,
    strategy: stratDef.id,
    strategyVersion: stratDef.version,
    configVersion: 1,
    symbol: symRow.canonicalSymbol,
    brokerSymbol: symRow.brokerSymbol,
    timeframe,
    environment,
    status: startImmediately ? "RUNNING" : "CREATED",
    riskPerTradePct,
    maxPositions,
    maxDailyLossPct,
    maxSpreadPips,
    allowedSessions,
    configuration: mergedConfig,
    todayPnl: 0,
    totalPnl: 0,
    openPositionsCount: 0,
    lastSignal: "CREATED: Ready for strategy evaluation",
  });

  await db.insert(auditLogs).values({
    category: "trading",
    severity: "INFO",
    subsystem: "BotManager",
    action: `Created bot '${name}' (${botId}) on ${symRow.canonicalSymbol} (${timeframe}) in ${environment} mode [Config v1]`,
    botId,
    strategy: stratDef.id,
    environment,
  });

  const [created] = await db.select().from(bots).where(eq(bots.id, botId)).limit(1);
  return NextResponse.json(created, { status: 201 });
}
