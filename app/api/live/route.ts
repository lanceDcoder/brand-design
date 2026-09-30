import { NextRequest, NextResponse } from "next/server";
import { liveMarket } from "@/lib/forex/live";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  // This personal terminal has no user authentication. Keep account data local.
  const host = req.headers.get("host")?.split(":")[0];
  if (!["localhost", "127.0.0.1"].includes(host || "") || req.headers.get("sec-fetch-site") === "cross-site") {
    return NextResponse.json({ error: "Broker access is available only on the local terminal." }, { status: 403 });
  }
  const params = req.nextUrl.searchParams;
  const provider = params.get("provider") || "mt5";
  if (provider !== "mt5" && provider !== "oanda") return NextResponse.json({ error: "Unsupported broker adapter" }, { status: 400 });
  try {
    const symbol = params.get("symbol") || "EURUSD";
    return NextResponse.json(await liveMarket(provider, symbol, params.get("timeframe") || "M5", params.get("brokerSymbol") || symbol), { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    return NextResponse.json({ error: error instanceof Error ? error.message : "Broker unavailable", connected: false }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
