export const TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"] as const;
export type Provider = "mt5" | "oanda";
export interface LiveAccount { broker: string; account: string; currency: string; balance: number; equity: number; mode: string }
export interface LiveCandle { timestamp: string; open: number; high: number; low: number; close: number; volume: number }
export interface LiveMarket {
  provider: Provider; symbol: string; brokerSymbol: string; timeframe: string; digits: number;
  bid: number; ask: number; timestamp: string; stale: boolean; tradeable: boolean;
  candles: LiveCandle[]; account: LiveAccount;
}

async function request(url: string, token: string) {
  const response = await fetch(url, { headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: AbortSignal.timeout(12000) });
  if (!response.ok) {
    if (url.startsWith("http://127.0.0.1:5051/")) {
      const failure = await response.json().catch(() => null);
      if (typeof failure?.error === "string") throw new Error(failure.error);
    }
    throw new Error(`Broker connection failed (HTTP ${response.status}). Check local credentials, terminal and account permissions.`);
  }
  return response.json();
}

export async function liveMarket(provider: Provider, symbol: string, timeframe: string, brokerSymbol: string): Promise<LiveMarket> {
  if (!/^[A-Z]{6}$/.test(symbol) || !TIMEFRAMES.includes(timeframe as typeof TIMEFRAMES[number]) || !/^[A-Za-z0-9._-]{1,64}$/.test(brokerSymbol)) {
    throw new Error("Select a valid forex pair, timeframe and broker symbol.");
  }
  let result: LiveMarket;
  if (provider === "mt5") {
    const token = process.env.MT5_BRIDGE_TOKEN;
    if (!token) throw new Error("Set MT5_BRIDGE_TOKEN in .env.local and start the local MT5 bridge. See BROKER_SETUP.md.");
    const params = new URLSearchParams({ symbol, timeframe, brokerSymbol });
    result = await request(`http://127.0.0.1:5051/market?${params}`, token);
  } else {
    const token = process.env.OANDA_API_TOKEN;
    const accountId = process.env.OANDA_ACCOUNT_ID;
    if (!token || !accountId) throw new Error("Set OANDA_API_TOKEN and OANDA_ACCOUNT_ID in .env.local, then restart Next.js.");
    const environment = process.env.OANDA_ENVIRONMENT || "practice";
    if (!["practice", "live"].includes(environment)) throw new Error("OANDA_ENVIRONMENT must be practice or live.");
    const host = environment === "live" ? "https://api-fxtrade.oanda.com" : "https://api-fxpractice.oanda.com";
    const instrument = `${symbol.slice(0, 3)}_${symbol.slice(3)}`;
    const accountPath = `${host}/v3/accounts/${encodeURIComponent(accountId)}`;
    const [summary, pricing, history] = await Promise.all([
      request(`${accountPath}/summary`, token),
      request(`${accountPath}/pricing?instruments=${instrument}`, token),
      request(`${host}/v3/instruments/${instrument}/candles?count=120&price=M&granularity=${timeframe === "D1" ? "D" : timeframe}`, token),
    ]);
    const price = pricing.prices?.[0];
    if (!price?.bids?.length || !price?.asks?.length) throw new Error("Broker returned no executable quote for this symbol.");
    result = {
      provider, symbol, brokerSymbol: instrument, timeframe, digits: symbol.endsWith("JPY") ? 3 : 5,
      bid: Number(price.bids[0].price), ask: Number(price.asks[0].price), timestamp: price.time,
      stale: true, tradeable: price.status === "tradeable",
      candles: history.candles.map((c: { time: string; mid: { o: string; h: string; l: string; c: string }; volume: number }) => ({
        timestamp: c.time, open: Number(c.mid.o), high: Number(c.mid.h), low: Number(c.mid.l), close: Number(c.mid.c), volume: c.volume,
      })),
      account: { broker: "OANDA", account: String(summary.account.id), currency: summary.account.currency,
        balance: Number(summary.account.balance), equity: Number(summary.account.NAV), mode: environment },
    };
  }
  const age = Date.now() - Date.parse(result.timestamp);
  if (!Number.isFinite(age) || !Number.isFinite(result.bid) || !Number.isFinite(result.ask) || result.bid <= 0 || result.ask < result.bid || !result.candles?.length) {
    throw new Error("Broker returned invalid or unavailable market data.");
  }
  if (result.candles.some(c => !Number.isFinite(Date.parse(c.timestamp)) ||
    ![c.open, c.high, c.low, c.close, c.volume].every(Number.isFinite) ||
    c.low <= 0 || c.high < Math.max(c.open, c.close) || c.low > Math.min(c.open, c.close))) {
    throw new Error("Broker returned invalid candle data.");
  }
  result.stale = age > 30000 || age < -5000;
  return result;
}
