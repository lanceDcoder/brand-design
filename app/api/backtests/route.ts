import { db } from "@/db";
import { auditLogs, backtestRuns, symbols } from "@/db/schema";
import { resolveCanonicalSymbol, runBacktestSimulation } from "@/lib/forex/engine";
import { ensureSeeded } from "@/lib/forex/service";
import { desc, eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  await ensureSeeded();
  const rows = await db.select().from(backtestRuns).orderBy(desc(backtestRuns.createdAt)).limit(20);
  return NextResponse.json({ backtests: rows });
}

export async function POST(req: NextRequest) {
  await ensureSeeded();
  const body = await req.json();

  const strategy = String(body.strategy || "TREND_FOLLOWING").toUpperCase();
  const canonical = resolveCanonicalSymbol(String(body.symbol || "EURUSD"));
  const timeframe = String(body.timeframe || "H1").toUpperCase();
  const initialBalance = Number(body.initialBalance || 100000);
  const riskPerTradePct = Number(body.riskPerTradePct || 0.5);
  const spreadPips = Number(body.spreadPips ?? 1.2);
  const slippagePips = Number(body.slippagePips ?? 0.25);
  const commissionPerLot = Number(body.commissionPerLot ?? 7.0);
  const barsCount = Math.min(300, Math.max(50, Number(body.barsCount || 140)));

  const [spec] = await db
    .select()
    .from(symbols)
    .where(eq(symbols.canonicalSymbol, canonical))
    .limit(1);

  if (!spec) {
    return NextResponse.json({ error: `Symbol ${canonical} not found` }, { status: 400 });
  }

  const sim = runBacktestSimulation({
    strategyCode: strategy,
    symbolSpec: spec,
    timeframe,
    initialBalance,
    riskPerTradePct,
    spreadPips,
    slippagePips,
    commissionPerLot,
    barsCount,
  });

  const runId = `BT-${canonical}-${timeframe}-${Date.now().toString(36).toUpperCase().slice(-4)}`;
  const name =
    String(body.name || "").trim() ||
    `${canonical} ${timeframe} ${strategy} (${barsCount} bars)`;

  await db.insert(backtestRuns).values({
    id: runId,
    name,
    strategy,
    symbol: canonical,
    timeframe,
    initialBalance: sim.initialBalance,
    finalBalance: sim.finalBalance,
    totalTrades: sim.metrics.totalTrades,
    winRate: sim.metrics.winRate,
    profitFactor: sim.metrics.profitFactor,
    expectancy: sim.metrics.expectancy,
    maxDrawdownPct: sim.metrics.maxDrawdownPct,
    netProfit: sim.metrics.netProfit,
    sharpeRatio: sim.metrics.sharpeRatio,
    sortinoRatio: sim.metrics.sortinoRatio,
    spreadPips,
    slippagePips,
    commissionPerLot,
    walkForwardJson: sim.walkForward,
    equityCurveJson: sim.equityCurve,
    drawdownCurveJson: sim.drawdownCurve,
    tradesJson: sim.trades,
    monthlyJson: sim.monthlyPerformance,
  });

  await db.insert(auditLogs).values({
    category: "trading",
    severity: "INFO",
    subsystem: "BacktestEngine",
    action: `Completed backtest ${runId}: ${name} | Net P/L: $${sim.metrics.netProfit} | Win Rate: ${sim.metrics.winRate}% | Max DD: ${sim.metrics.maxDrawdownPct}%`,
    strategy,
    environment: "BACKTEST",
  });

  const [created] = await db.select().from(backtestRuns).where(eq(backtestRuns.id, runId)).limit(1);
  return NextResponse.json(created, { status: 201 });
}
