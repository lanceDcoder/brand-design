import { db } from "@/db";
import { auditLogs, symbols } from "@/db/schema";
import { generateHistoricalCandles, resolveCanonicalSymbol } from "@/lib/forex/engine";
import { ensureSeeded } from "@/lib/forex/service";
import { eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  await ensureSeeded();
  const { searchParams } = new URL(req.url);
  const candleSymbol = searchParams.get("candles");
  const timeframe = searchParams.get("timeframe") || "H1";

  const rows = await db.select().from(symbols);

  if (candleSymbol) {
    const canonical = resolveCanonicalSymbol(candleSymbol);
    const spec = rows.find((s) => s.canonicalSymbol === canonical) || rows[0];
    const candles = generateHistoricalCandles(spec, timeframe, 72);
    return NextResponse.json({ symbol: spec.canonicalSymbol, brokerSymbol: spec.brokerSymbol, timeframe, candles });
  }

  return NextResponse.json({ markets: rows });
}

export async function POST(req: NextRequest) {
  await ensureSeeded();
  const body = await req.json();
  const canonical = String(body.canonicalSymbol || "").toUpperCase().trim();
  const brokerSymbol = String(body.brokerSymbol || canonical).trim();

  if (!/^[A-Z]{6}$/.test(canonical)) {
    return NextResponse.json(
      { error: "Canonical symbol must be a 6-letter ISO Forex pair (e.g., EURUSD, NZDCAD)" },
      { status: 400 }
    );
  }

  const existing = await db
    .select()
    .from(symbols)
    .where(eq(symbols.canonicalSymbol, canonical))
    .limit(1);

  if (existing.length > 0) {
    await db
      .update(symbols)
      .set({
        brokerSymbol,
        maxSpreadPips: typeof body.maxSpreadPips === "number" ? body.maxSpreadPips : existing[0].maxSpreadPips,
        enabled: typeof body.enabled === "boolean" ? body.enabled : existing[0].enabled,
      })
      .where(eq(symbols.canonicalSymbol, canonical));

    await db.insert(auditLogs).values({
      category: "MT5",
      severity: "INFO",
      subsystem: "SymbolRegistry",
      action: `Updated broker symbol mapping: canonical=${canonical} -> broker=${brokerSymbol}`,
    });

    return NextResponse.json({ updated: true, canonicalSymbol: canonical, brokerSymbol });
  }

  const isJpy = canonical.endsWith("JPY");
  await db.insert(symbols).values({
    canonicalSymbol: canonical,
    brokerSymbol,
    baseCurrency: canonical.slice(0, 3),
    quoteCurrency: canonical.slice(3, 6),
    category: "CROSS",
    digits: isJpy ? 3 : 5,
    point: isJpy ? 0.001 : 0.00001,
    pipSize: isJpy ? 0.01 : 0.0001,
    tickSize: isJpy ? 0.001 : 0.00001,
    tickValue: isJpy ? 0.66 : 1.0,
    contractSize: 100000,
    minVolume: 0.01,
    maxVolume: 100.0,
    volumeStep: 0.01,
    maxSpreadPips: Number(body.maxSpreadPips || 2.5),
    bid: Number(body.bid || (isJpy ? 110.5 : 1.12)),
    ask: Number(body.bid || (isJpy ? 110.5 : 1.12)) + (isJpy ? 0.015 : 0.00015),
    spreadPips: 1.5,
    dailyChangePct: 0.05,
    enabled: true,
  });

  return NextResponse.json({ created: true, canonicalSymbol: canonical, brokerSymbol }, { status: 201 });
}
