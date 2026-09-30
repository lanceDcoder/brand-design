"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { OhlcCandlestickChart } from "./TerminalCharts";
import type { LiveMarket, Provider } from "@/lib/forex/live";

export function LiveTerminal() {
  const [provider, setProvider] = useState<Provider>("mt5");
  const [symbol, setSymbol] = useState("EURUSD");
  const [brokerSymbol, setBrokerSymbol] = useState("EURUSD");
  const [timeframe, setTimeframe] = useState("M5");
  const [connected, setConnected] = useState(false);
  const [data, setData] = useState<LiveMarket | null>(null);
  const [error, setError] = useState("");
  const [clock, setClock] = useState(() => Date.now());

  useEffect(() => {
    const timer = setInterval(() => setClock(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!connected) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const query = new URLSearchParams({ provider, symbol, brokerSymbol, timeframe });
        const response = await fetch(`/api/live?${query}`, { signal: controller.signal, cache: "no-store" });
        const value = await response.json();
        if (!response.ok) throw new Error(value.error || "Broker connection failed");
        if (!controller.signal.aborted) { setData(value); setError(""); }
      } catch (e) {
        if (!controller.signal.aborted) { setData(null); setError(e instanceof Error ? e.message : "Feed unavailable"); }
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(poll, 2000);
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [connected, provider, symbol, brokerSymbol, timeframe]);

  const age = data ? Math.max(0, Math.floor((clock - Date.parse(data.timestamp)) / 1000)) : null;
  const stale = Boolean(data && (data.stale || (age ?? 0) > 30));
  const inputClass = "mt-2 block w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-white";
  return <main className="min-h-screen bg-[#0A0E17] p-4 text-slate-100 md:p-8">
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div><p className="text-xs uppercase tracking-widest text-sky-400">FX Terminal / Broker market data</p><h1 className="mt-2 text-3xl font-semibold">Live price action</h1></div>
        <Link href="/simulation" className="rounded border border-slate-700 px-4 py-2 text-sm">Simulation workspace</Link>
      </header>
      <p className="text-sm text-slate-400">Real broker bid/ask and OHLC candles, refreshed every two seconds. Account access is read-only; bot execution remains in the separate simulation workspace.</p>
      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5">
        <h2 className="text-lg font-semibold">Link a broker</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <label className="text-sm">Connection<select disabled={connected} className={inputClass} value={provider} onChange={e => setProvider(e.target.value as Provider)}><option value="mt5">MetaTrader 5 broker</option><option value="oanda">OANDA v20 API</option></select></label>
          <label className="text-sm">Forex pair<input disabled={connected} className={inputClass} value={symbol} maxLength={6} onChange={e => { const value = e.target.value.toUpperCase(); setSymbol(value); setBrokerSymbol(value); }} /></label>
          <label className="text-sm">{provider === "mt5" ? "Exact MT5 symbol (e.g. EURUSDm)" : "OANDA instrument"}<input disabled={connected || provider === "oanda"} className={inputClass} value={provider === "oanda" ? `${symbol.slice(0, 3)}_${symbol.slice(3)}` : brokerSymbol} onChange={e => setBrokerSymbol(e.target.value)} /></label>
          <label className="text-sm">Timeframe<select className={inputClass} value={timeframe} onChange={e => { setData(null); setError(""); setTimeframe(e.target.value); }}>{["M1", "M5", "M15", "M30", "H1", "H4", "D1"].map(tf => <option key={tf}>{tf}</option>)}</select></label>
        </div>
        <button className="mt-5 rounded bg-sky-500 px-5 py-2 font-semibold text-slate-950 disabled:opacity-50" disabled={!/^[A-Z]{6}$/.test(symbol) || !brokerSymbol} onClick={() => { setConnected(!connected); setData(null); setError(""); }}>{connected ? "Disconnect feed" : "Connect & verify account"}</button>
        <p className="mt-3 text-xs text-slate-400">Disconnect stops this view’s polling. Your desktop MT5 terminal stays signed in.</p>
      </section>
      <div role="status" aria-live="polite" className={`rounded border p-4 text-sm ${error || stale ? "border-amber-700 text-amber-300" : "border-slate-700 text-slate-300"}`}>
        {error || (data ? `${stale ? "STALE / market may be closed" : data.tradeable ? "LIVE BROKER QUOTE" : "MARKET NOT TRADEABLE"} · ${data.account.broker} · Last tick ${age}s ago` : connected ? "Connecting to broker and verifying account…" : "Disconnected. Configure your broker below, then connect.")}
      </div>
      {data && <>
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[ ["Bid / Ask", `${data.bid.toFixed(data.digits)} / ${data.ask.toFixed(data.digits)}`], ["Spread", `${((data.ask - data.bid) / (symbol.endsWith("JPY") ? 0.01 : 0.0001)).toFixed(2)} pips`], ["Broker account", `${data.account.account} · ${data.account.mode}`], ["Equity", `${data.account.equity.toLocaleString()} ${data.account.currency}`] ].map(([label, value]) => <div key={label} className="rounded border border-slate-800 bg-slate-900 p-4"><p className="text-xs text-slate-400">{label}</p><p className="mt-2 font-mono text-sm">{value}</p></div>)}
        </section>
        <OhlcCandlestickChart candles={data.candles} symbol={data.symbol} brokerSymbol={data.brokerSymbol} timeframe={data.timeframe} digits={data.digits} />
        <p className="text-xs text-slate-500">Broker tick: {new Date(data.timestamp).toISOString()} · {provider === "mt5" ? "MT5 bid candles, tick volume" : "OANDA midpoint candles, quote volume"} · Latest candle may still be forming.</p>
      </>}
      <section className="rounded-xl border border-slate-800 p-5 text-sm text-slate-300">
        <h2 className="mb-3 text-lg font-semibold text-white">Connection setup</h2>
        {provider === "mt5" ? <ol className="list-decimal space-y-2 pl-5"><li>Install your broker’s Windows MT5 terminal and sign into its demo or live account.</li><li>In this project’s private <code>.env.local</code>, set <code>MT5_BRIDGE_TOKEN</code> to a random string of at least 32 characters. Set <code>MT5_TERMINAL_PATH</code> if needed.</li><li>Install the Python dependencies, then run <code>python scripts/mt5_bridge.py</code>. Restart Next.js after changing environment settings.</li><li>Enter the exact symbol shown in MT5 Market Watch and select Connect.</li></ol> : <ol className="list-decimal space-y-2 pl-5"><li>Use an OANDA account with v20 API access.</li><li>Set <code>OANDA_API_TOKEN</code>, <code>OANDA_ACCOUNT_ID</code> and <code>OANDA_ENVIRONMENT=practice</code> (or <code>live</code>) in your private <code>.env.local</code>.</li><li>Restart Next.js and select Connect.</li></ol>}
        <p className="mt-4 text-slate-400">MT5 works through your broker’s supported terminal. Brokers without MT5 or OANDA v20 need a dedicated API adapter; there is no universal broker login. Full setup is in BROKER_SETUP.md. Keep credentials in local configuration, never in chat.</p>
      </section>
    </div>
  </main>;
}
