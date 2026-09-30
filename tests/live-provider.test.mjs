import { test } from "node:test";
import assert from "node:assert/strict";
import { liveMarket } from "../src/lib/forex/live.ts";

test("live providers validate input, credentials, stale quotes and outages", async () => {
  const previous = { ...process.env };
  const originalFetch = global.fetch;
  try {
    delete process.env.MT5_BRIDGE_TOKEN;
    await assert.rejects(liveMarket("mt5", "EURUSD", "BAD", "EURUSD"), /valid forex/);
    await assert.rejects(liveMarket("mt5", "EURUSD", "M5", "EURUSD"), /MT5_BRIDGE_TOKEN/);
    process.env.MT5_BRIDGE_TOKEN = "test-private-token";
    const payload = { bid: 1.1, ask: 1.1002, timestamp: new Date(Date.now() - 60000).toISOString(), candles: [{ timestamp: new Date().toISOString(), open: 1.1, high: 1.2, low: 1, close: 1.15, volume: 1 }], stale: false };
    global.fetch = async (_url, options) => {
      assert.equal(options.headers.Authorization, "Bearer test-private-token");
      return Response.json(payload);
    };
    assert.equal((await liveMarket("mt5", "EURUSD", "M5", "EURUSDm")).stale, true);
    payload.timestamp = new Date().toISOString();
    assert.equal((await liveMarket("mt5", "EURUSD", "M5", "EURUSDm")).stale, false);
    global.fetch = async () => new Response("secret upstream text", { status: 401 });
    await assert.rejects(liveMarket("mt5", "EURUSD", "M5", "EURUSDm"), /HTTP 401/);
    process.env.OANDA_API_TOKEN = "test-oanda";
    process.env.OANDA_ACCOUNT_ID = "123";
    process.env.OANDA_ENVIRONMENT = "practice";
    global.fetch = async (url) => {
      assert.ok(url.startsWith("https://api-fxpractice.oanda.com/"));
      if (url.includes("/summary")) return Response.json({ account: { id: "123", currency: "USD", balance: "100", NAV: "101" } });
      if (url.includes("/pricing")) return Response.json({ prices: [{ bids: [{ price: "1.1" }], asks: [{ price: "1.1002" }], time: new Date().toISOString(), status: "tradeable" }] });
      assert.ok(url.includes("granularity=D"));
      return Response.json({ candles: [{ time: new Date().toISOString(), mid: { o: "1.1", h: "1.2", l: "1", c: "1.15" }, volume: 4 }] });
    };
    const result = await liveMarket("oanda", "EURUSD", "D1", "EURUSD");
    assert.equal(result.account.equity, 101);
    assert.equal(result.brokerSymbol, "EUR_USD");
    assert.equal(result.candles[0].close, 1.15);
  } finally {
    global.fetch = originalFetch;
    for (const key of ["MT5_BRIDGE_TOKEN", "OANDA_API_TOKEN", "OANDA_ACCOUNT_ID", "OANDA_ENVIRONMENT"]) {
      if (previous[key] === undefined) delete process.env[key]; else process.env[key] = previous[key];
    }
  }
});
