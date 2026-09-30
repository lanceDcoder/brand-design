import { db } from "@/db";
import { accounts, trades } from "@/db/schema";
import { computePerformanceAnalytics } from "@/lib/forex/engine";
import { ensureSeeded } from "@/lib/forex/service";
import { asc } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  await ensureSeeded();
  const { searchParams } = new URL(req.url);
  const symbolFilter = searchParams.get("symbol");
  const strategyFilter = searchParams.get("strategy");
  const botFilter = searchParams.get("bot");
  const timeframeFilter = searchParams.get("timeframe");
  const environmentFilter = searchParams.get("environment");

  const [acct] = await db.select().from(accounts).limit(1);
  const allTrades = await db.select().from(trades).orderBy(asc(trades.timestamp));

  const filtered = allTrades.filter((t) => {
    if (symbolFilter && symbolFilter !== "ALL" && t.symbol !== symbolFilter) return false;
    if (strategyFilter && strategyFilter !== "ALL" && t.strategy !== strategyFilter) return false;
    if (botFilter && botFilter !== "ALL" && t.bot !== botFilter) return false;
    if (timeframeFilter && timeframeFilter !== "ALL" && t.timeframe !== timeframeFilter) return false;
    if (environmentFilter && environmentFilter !== "ALL" && t.environment !== environmentFilter) return false;
    return true;
  });

  const analytics = computePerformanceAnalytics(
    filtered as unknown as Array<Record<string, unknown>>,
    acct?.initialBalance || 100000
  );

  return NextResponse.json(analytics);
}
