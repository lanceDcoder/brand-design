import { db } from "@/db";
import { accounts, positions, riskEvents, symbols } from "@/db/schema";
import {
  calculateCurrencyExposure,
  calculateLotSize,
  resolveCanonicalSymbol,
} from "@/lib/forex/engine";
import { ensureSeeded } from "@/lib/forex/service";
import { desc, eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  await ensureSeeded();
  const [[acct], openPos, allSymbols, events] = await Promise.all([
    db.select().from(accounts).limit(1),
    db.select().from(positions),
    db.select().from(symbols),
    db.select().from(riskEvents).orderBy(desc(riskEvents.createdAt)).limit(50),
  ]);

  const symMap = new Map(
    allSymbols.map((s) => [
      s.canonicalSymbol,
      {
        baseCurrency: s.baseCurrency,
        quoteCurrency: s.quoteCurrency,
        contractSize: s.contractSize,
      },
    ])
  );

  const equity = acct?.equity || 100000;
  const hwm = Math.max(acct?.highWaterMark || equity, equity);
  const startDaily = acct?.startingDailyEquity || equity;

  const currentDrawdownPct = hwm > 0 ? Number((((hwm - equity) / hwm) * 100).toFixed(2)) : 0;
  const dailyPnlUsd = Number((equity - startDaily).toFixed(2));
  const dailyLossPct =
    startDaily > 0 && dailyPnlUsd < 0
      ? Number(((Math.abs(dailyPnlUsd) / startDaily) * 100).toFixed(2))
      : 0;

  const currencyExposure = calculateCurrencyExposure(
    openPos.map((p) => ({ symbol: p.symbol, side: p.side, volume: p.volume })),
    symMap,
    equity
  );

  return NextResponse.json({
    account: acct,
    currentDrawdownPct,
    dailyPnlUsd,
    dailyLossPct,
    openPositionsCount: openPos.length,
    currencyExposure,
    riskEvents: events,
  });
}

export async function POST(req: NextRequest) {
  await ensureSeeded();
  const body = await req.json();
  const canonical = resolveCanonicalSymbol(String(body.symbol || "EURUSD"));
  const [spec] = await db
    .select()
    .from(symbols)
    .where(eq(symbols.canonicalSymbol, canonical))
    .limit(1);
  const [acct] = await db.select().from(accounts).limit(1);

  if (!spec || !acct) {
    return NextResponse.json({ error: "Invalid symbol or account" }, { status: 400 });
  }

  const accountEquity = Number(body.accountEquity || acct.equity);
  const riskPct = Number(body.riskPct || 0.5);
  const entryPrice = Number(body.entryPrice || spec.ask);
  const stopLossPrice = Number(body.stopLossPrice || entryPrice - 20 * spec.pipSize);

  const effectiveRiskPct = Math.min(riskPct, acct.maxRiskPerTradePct);
  const lots = calculateLotSize({
    accountEquity,
    riskPct: effectiveRiskPct,
    entryPrice,
    stopLossPrice,
    spec,
  });

  const slPips = Number((Math.abs(entryPrice - stopLossPrice) / spec.pipSize).toFixed(1));
  const riskAmountUsd = Number(((accountEquity * effectiveRiskPct) / 100).toFixed(2));

  return NextResponse.json({
    symbol: spec.canonicalSymbol,
    brokerSymbol: spec.brokerSymbol,
    calculatedLots: lots,
    effectiveRiskPct,
    requestedRiskPct: riskPct,
    stricterRuleApplied: effectiveRiskPct < riskPct,
    stopDistancePips: slPips,
    riskAmountUsd,
    tickSize: spec.tickSize,
    tickValue: spec.tickValue,
    minVolume: spec.minVolume,
    maxVolume: spec.maxVolume,
    volumeStep: spec.volumeStep,
  });
}
