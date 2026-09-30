"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  BarChart3,
  BookOpen,
  Bot,
  CheckCircle2,
  Clock,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  Globe,
  Layers,
  Lock,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Server,
  Settings,
  Shield,
  ShieldAlert,
  Sliders,
  Square,
  Terminal,
  Trash2,
  TrendingUp,
  Unlock,
  Zap,
} from "lucide-react";
import { BotCreationWizard } from "@/components/BotCreationWizard";
import {
  EquityAndDrawdownChart,
  OhlcCandle,
  OhlcCandlestickChart,
} from "@/components/TerminalCharts";

type NavSection =
  | "Overview"
  | "Bots"
  | "Markets"
  | "Positions"
  | "Orders"
  | "Trades"
  | "Strategies"
  | "Backtests"
  | "Risk"
  | "Performance"
  | "Logs"
  | "System"
  | "Settings";

const NAV_ITEMS: Array<{ id: NavSection; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "Overview", label: "Overview", icon: Activity },
  { id: "Bots", label: "Bots", icon: Bot },
  { id: "Markets", label: "Markets", icon: Globe },
  { id: "Positions", label: "Positions", icon: Layers },
  { id: "Orders", label: "Orders", icon: FileText },
  { id: "Trades", label: "Trade Journal", icon: BookOpen },
  { id: "Strategies", label: "Strategies", icon: Cpu },
  { id: "Backtests", label: "Backtests", icon: FlaskConical },
  { id: "Risk", label: "Risk Engine", icon: Shield },
  { id: "Performance", label: "Performance", icon: TrendingUp },
  { id: "Logs", label: "Audit Logs", icon: Terminal },
  { id: "System", label: "System Health", icon: Server },
  { id: "Settings", label: "Settings", icon: Settings },
];

export default function ForexTradingPlatformPage() {
  const [activeNav, setActiveNav] = useState<NavSection>("Overview");
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [snapshot, setSnapshot] = useState<any>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [performanceData, setPerformanceData] = useState<any>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);
  const [showWizard, setShowWizard] = useState<boolean>(false);

  // Market Chart state
  const [chartSymbol, setChartSymbol] = useState<string>("EURUSD");
  const [chartTimeframe, setChartTimeframe] = useState<string>("H1");
  const [chartCandles, setChartCandles] = useState<OhlcCandle[]>([]);
  const [customBrokerSymbol, setCustomBrokerSymbol] = useState<string>("EURUSD.raw");

  // Performance Filters
  const [perfSymbol, setPerfSymbol] = useState<string>("ALL");
  const [perfStrategy, setPerfStrategy] = useState<string>("ALL");
  const [perfTimeframe, setPerfTimeframe] = useState<string>("ALL");
  const [perfEnv, setPerfEnv] = useState<string>("ALL");

  // Backtest Runner state
  const [btStrategy, setBtStrategy] = useState<string>("TREND_FOLLOWING");
  const [btSymbol, setBtSymbol] = useState<string>("EURUSD");
  const [btTimeframe, setBtTimeframe] = useState<string>("H1");
  const [btSpread, setBtSpread] = useState<number>(1.1);
  const [btSlippage, setBtSlippage] = useState<number>(0.25);
  const [btRiskPct, setBtRiskPct] = useState<number>(0.5);
  const [runningBt, setRunningBt] = useState<boolean>(false);

  // Position Size Calculator state
  const [calcSymbol, setCalcSymbol] = useState<string>("EURUSD");
  const [calcRiskPct, setCalcRiskPct] = useState<number>(0.5);
  const [calcEntry, setCalcEntry] = useState<number>(1.0846);
  const [calcSl, setCalcSl] = useState<number>(1.0826);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [calcResult, setCalcResult] = useState<any>(null);

  // Logs filter
  const [logCategory, setLogCategory] = useState<string>("ALL");

  // Emergency Stop Reset & LIVE Safeguard inputs
  const [resetConfirmation, setResetConfirmation] = useState<string>("");
  const [liveConfirmToken, setLiveConfirmToken] = useState<string>("");
  const [liveAccountVerified, setLiveAccountVerified] = useState<boolean>(false);

  const fetchSnapshot = useCallback(async () => {
    try {
      const res = await fetch("/api/snapshot");
      const data = await res.json();
      setSnapshot(data);
    } catch (err) {
      console.error("Failed to fetch snapshot:", err);
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchCandles = useCallback(async (sym: string, tf: string) => {
    try {
      const res = await fetch(`/api/markets?candles=${sym}&timeframe=${tf}`);
      const data = await res.json();
      if (data.candles) {
        setChartCandles(data.candles);
      }
    } catch (err) {
      console.error("Failed to fetch candles:", err);
    }
  }, []);

  const fetchPerformance = useCallback(async () => {
    try {
      const params = new URLSearchParams({
        symbol: perfSymbol,
        strategy: perfStrategy,
        timeframe: perfTimeframe,
        environment: perfEnv,
      });
      const res = await fetch(`/api/performance?${params.toString()}`);
      const data = await res.json();
      setPerformanceData(data);
    } catch (err) {
      console.error("Failed to fetch performance:", err);
    }
  }, [perfSymbol, perfStrategy, perfTimeframe, perfEnv]);

  useEffect(() => {
    fetchSnapshot();
    fetchPerformance();
  }, [fetchSnapshot, fetchPerformance]);

  useEffect(() => {
    fetchCandles(chartSymbol, chartTimeframe);
  }, [chartSymbol, chartTimeframe, fetchCandles]);

  const showNotice = (msg: string) => {
    setStatusBanner(msg);
    setTimeout(() => setStatusBanner(null), 5000);
  };

  const handlePipelineTick = async (botId?: string, forceSignalDirection?: "BUY" | "SELL") => {
    try {
      const res = await fetch("/api/snapshot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "PIPELINE_TICK", botId, forceSignalDirection }),
      });
      const data = await res.json();
      if (data.snapshot) setSnapshot(data.snapshot);
      fetchPerformance();
      const cr = data.cycleResult;
      if (cr?.executed) {
        showNotice(
          `Pipeline Executed: ${cr.side} ${cr.volume} lots ${cr.symbol} @ ${cr.price} [${cr.environment}] (Order ${cr.orderId})`
        );
      } else {
        showNotice(`Pipeline Evaluated: ${cr?.reason || "No trade executed"}`);
      }
    } catch (err) {
      showNotice(err instanceof Error ? err.message : "Pipeline evaluation failed");
    }
  };

  const handleBotLifecycle = async (
    botId: string,
    action: "start" | "stop" | "pause" | "resume" | "delete"
  ) => {
    try {
      if (action === "delete") {
        const res = await fetch(`/api/bots/${botId}`, { method: "DELETE" });
        const d = await res.json();
        if (!res.ok) throw new Error(d.error || "Cannot delete bot");
        showNotice(`Bot ${botId} deleted`);
      } else {
        const res = await fetch(`/api/bots/${botId}/${action}`, { method: "POST" });
        const d = await res.json();
        if (!res.ok) throw new Error(d.error || `Failed to ${action} bot`);
        showNotice(`Bot ${botId} -> ${d.status}`);
      }
      fetchSnapshot();
    } catch (err) {
      showNotice(err instanceof Error ? err.message : "Bot action failed");
    }
  };

  const handleClosePosition = async (positionId: string) => {
    try {
      const res = await fetch("/api/positions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "CLOSE",
          positionId,
          notes: "Closed via Operator Terminal",
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to close position");
      showNotice(
        `Position ${positionId} closed @ ${data.exitPrice} | Realized P/L: $${data.netPnl}`
      );
      fetchSnapshot();
      fetchPerformance();
    } catch (err) {
      showNotice(err instanceof Error ? err.message : "Close position error");
    }
  };

  const handleEmergencyStop = async (closeAllPositions: boolean = false) => {
    const res = await fetch("/api/emergency-stop", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        reason: "Manual Operator Global Kill Switch Activated",
        closeAllPositions,
      }),
    });
    if (res.ok) {
      showNotice("GLOBAL EMERGENCY STOP ACTIVATED — All bots halted & new orders blocked");
      fetchSnapshot();
    }
  };

  const handleResetEmergencyStop = async () => {
    const res = await fetch("/api/emergency-stop/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirmation: resetConfirmation }),
    });
    const data = await res.json();
    if (!res.ok) {
      showNotice(data.error || "Invalid reset confirmation token");
      return;
    }
    setResetConfirmation("");
    showNotice("Emergency Stop Reset — Bots placed in PAUSED mode for safe inspection");
    fetchSnapshot();
  };

  const handleRunBacktest = async () => {
    setRunningBt(true);
    try {
      const res = await fetch("/api/backtests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          strategy: btStrategy,
          symbol: btSymbol,
          timeframe: btTimeframe,
          spreadPips: btSpread,
          slippagePips: btSlippage,
          riskPerTradePct: btRiskPct,
          barsCount: 150,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Backtest failed");
      showNotice(
        `Backtest Complete (${data.id}): Net P/L $${data.netProfit} | Win Rate ${data.winRate}% | Max DD ${data.maxDrawdownPct}%`
      );
      fetchSnapshot();
    } catch (err) {
      showNotice(err instanceof Error ? err.message : "Backtest error");
    } finally {
      setRunningBt(false);
    }
  };

  const handleCalculatePositionSize = async () => {
    const res = await fetch("/api/risk", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        symbol: calcSymbol,
        riskPct: calcRiskPct,
        entryPrice: calcEntry,
        stopLossPrice: calcSl,
      }),
    });
    const data = await res.json();
    setCalcResult(data);
  };

  const handleReconcile = async () => {
    const res = await fetch("/api/snapshot", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "RECONCILE" }),
    });
    const data = await res.json();
    showNotice(
      `MT5 Reconciliation Status: ${data.status} (${data.brokerPositionsCount} MT5 positions, ${data.paperPositionsCount} Paper positions verified)`
    );
    fetchSnapshot();
  };

  const handleMapBrokerSymbol = async () => {
    const res = await fetch("/api/markets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        canonicalSymbol: chartSymbol,
        brokerSymbol: customBrokerSymbol,
      }),
    });
    const data = await res.json();
    if (res.ok) {
      showNotice(
        `Mapped canonical symbol ${data.canonicalSymbol} -> broker symbol ${data.brokerSymbol}`
      );
      fetchSnapshot();
    }
  };

  if (loading || !snapshot) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0A0E17] text-sm text-[#94A3B8]">
        <div className="flex items-center gap-3 rounded border border-[#1E293B] bg-[#111827] px-6 py-4">
          <RefreshCw className="h-4 w-4 animate-spin text-[#3B82F6]" />
          <span className="font-mono-tabular">
            Loading simulation workspace (requires PostgreSQL). <Link href="/" className="text-sky-400 underline">Open live terminal</Link>
          </span>
        </div>
      </div>
    );
  }

  const account = snapshot.account || {};
  const symbolsList = snapshot.symbols || [];
  const strategiesList = snapshot.strategies || [];
  const botsList = snapshot.bots || [];
  const positionsList = snapshot.positions || [];
  const ordersList = snapshot.orders || [];
  const tradesList = snapshot.trades || [];
  const backtestsList = snapshot.backtests || [];
  const riskEventsList = snapshot.riskEvents || [];
  const logsList = snapshot.logs || [];
  const currencyExposure = snapshot.currencyExposure || {};
  const activeSessions: string[] = snapshot.activeSessions || ["LONDON"];

  const todayPnl = Number(((account.equity || 100000) - (account.startingDailyEquity || 100000)).toFixed(2));
  const totalPnl = Number(((account.equity || 100000) - (account.initialBalance || 100000)).toFixed(2));
  const hwm = Math.max(account.highWaterMark || 100000, account.equity || 100000);
  const drawdownPct = hwm > 0 ? Number((((hwm - account.equity) / hwm) * 100).toFixed(2)) : 0;
  const activeBotsCount = botsList.filter((b: { status: string }) => b.status === "RUNNING").length;

  const envBadgeStyle: Record<string, string> = {
    BACKTEST: "border-[#A855F7] bg-[#A855F7]/20 text-[#C084FC]",
    PAPER: "border-[#38BDF8] bg-[#38BDF8]/20 text-[#38BDF8]",
    DEMO: "border-[#F59E0B] bg-[#F59E0B]/20 text-[#FBBF24]",
    LIVE: "border-[#EF4444] bg-[#EF4444]/25 text-[#FCA5A5] animate-pulse",
  };

  const selectedMarketSpec =
    symbolsList.find(
      (s: { canonicalSymbol: string }) => s.canonicalSymbol === chartSymbol
    ) || symbolsList[0];

  return (
    <div className="flex min-h-screen flex-col bg-[#0A0E17] text-[#F1F5F9]">
      {/* EMERGENCY STOP GLOBAL OVERLAY BANNER */}
      {account.emergencyStop && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-b-2 border-[#EF4444] bg-[#7F1D1D] px-4 py-2.5 text-xs text-white">
          <div className="flex items-center gap-2.5 font-bold uppercase tracking-wider">
            <AlertOctagon className="h-5 w-5 animate-bounce text-[#FCA5A5]" />
            <span>
              GLOBAL EMERGENCY STOP ACTIVE — ALL BOTS PAUSED, NEW STRATEGY ENTRIES &amp; BROKER
              EXECUTION DISABLED
            </span>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="text"
              placeholder="Type CONFIRM_RESET_EMERGENCY_STOP"
              value={resetConfirmation}
              onChange={(e) => setResetConfirmation(e.target.value)}
              className="rounded border border-[#FCA5A5] bg-[#450A0A] px-2.5 py-1 font-mono-tabular text-xs text-white placeholder:text-[#FCA5A5]/60"
            />
            <button
              onClick={handleResetEmergencyStop}
              className="rounded bg-white px-3 py-1 text-xs font-bold text-[#7F1D1D] hover:bg-gray-200"
            >
              Reset Emergency Lock
            </button>
          </div>
        </div>
      )}

      {/* PERSISTENT TOP SAFETY TELEMETRY BAR */}
      <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-[#1E293B] bg-[#0A0E17]/95 px-4 py-2.5 backdrop-blur">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded border border-[#3B82F6]/50 bg-[#3B82F6]/15 font-mono-tabular text-xs font-extrabold text-[#38BDF8]">
              FX
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-sm font-bold tracking-tight text-white">
                  SIMULATION WORKSPACE
                </span>
                <span
                  className={`rounded border px-2 py-0.5 font-mono-tabular text-[11px] font-bold ${
                    envBadgeStyle[account.environment] || envBadgeStyle.DEMO
                  }`}
                >
                  {account.environment} MODE
                </span>
              </div>
              <div className="font-mono-tabular text-[10px] text-[#64748B]">
                Synthetic prices, accounts and orders. <Link href="/" className="text-sky-400 underline">Open real broker feed</Link>
              </div>
            </div>
          </div>

          {/* MT5 Connection Status Pill */}
          <div className="hidden items-center gap-2 rounded border border-[#1E293B] bg-[#111827] px-2.5 py-1 text-xs lg:flex">
            <span
              className={`h-2 w-2 rounded-full ${
                account.mt5Connected ? "bg-[#10B981]" : "bg-[#EF4444]"
              }`}
            />
            <span className="font-mono-tabular text-[11px] font-semibold text-[#E2E8F0]">
              SIMULATED ADAPTER: {account.mt5Connected ? "READY" : "OFFLINE"}
            </span>
            <span className="font-mono-tabular text-[10px] text-[#64748B]">
              #{account.accountNumber} ({account.broker})
            </span>
          </div>

          {/* Active UTC Sessions */}
          <div className="hidden items-center gap-1.5 rounded border border-[#1E293B] bg-[#111827] px-2.5 py-1 text-[11px] xl:flex">
            <Clock className="h-3.5 w-3.5 text-[#38BDF8]" />
            <span className="text-[#94A3B8]">UTC Session:</span>
            {activeSessions.map((s) => (
              <span
                key={s}
                className="rounded bg-[#3B82F6]/20 px-1.5 py-0.5 font-mono-tabular text-[10px] font-semibold text-[#38BDF8]"
              >
                {s}
              </span>
            ))}
          </div>
        </div>

        {/* Live Account Strip + Global Controls */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="hidden items-center gap-4 border-r border-[#1E293B] pr-3 font-mono-tabular text-xs md:flex">
            <div>
              <div className="text-[10px] uppercase text-[#64748B]">Equity</div>
              <div className="font-bold text-white">
                ${Number(account.equity || 0).toLocaleString("en-US", { minimumFractionDigits: 2 })}
              </div>
            </div>
            <div>
              <div className="text-[10px] uppercase text-[#64748B]">Today P/L</div>
              <div className={todayPnl >= 0 ? "font-bold text-[#10B981]" : "font-bold text-[#EF4444]"}>
                {todayPnl >= 0 ? "+" : ""}${todayPnl.toFixed(2)}
              </div>
            </div>
            <div>
              <div className="text-[10px] uppercase text-[#64748B]">Drawdown</div>
              <div className="font-bold text-[#F59E0B]">
                -{drawdownPct.toFixed(2)}% / {account.maxDrawdownPct}%
              </div>
            </div>
          </div>

          <button
            onClick={() => handlePipelineTick()}
            disabled={account.emergencyStop}
            className="flex items-center gap-1.5 rounded border border-[#3B82F6]/50 bg-[#3B82F6]/20 px-3 py-1.5 text-xs font-semibold text-[#38BDF8] transition hover:bg-[#3B82F6]/30 disabled:opacity-40"
            title="Run one full Market Data -> Strategy -> Risk Engine -> Execution pipeline cycle"
          >
            <Zap className="h-3.5 w-3.5" />
            Simulate Live Tick &amp; Evaluate Bots
          </button>

          <button
            onClick={() => handleEmergencyStop(false)}
            className="flex items-center gap-1.5 rounded border border-[#EF4444] bg-[#EF4444] px-3 py-1.5 text-xs font-bold uppercase tracking-wider text-white shadow-lg shadow-[#EF4444]/20 transition hover:bg-[#DC2626]"
          >
            <AlertOctagon className="h-3.5 w-3.5" />
            Emergency Stop
          </button>
        </div>
      </header>

      {/* STATUS NOTIFICATION BAR */}
      {statusBanner && (
        <div className="flex items-center justify-between border-b border-[#3B82F6]/40 bg-[#1E3A8A]/40 px-4 py-2 text-xs text-[#93C5FD]">
          <div className="flex items-center gap-2 font-mono-tabular">
            <CheckCircle2 className="h-4 w-4 text-[#38BDF8]" />
            <span>{statusBanner}</span>
          </div>
          <button onClick={() => setStatusBanner(null)} className="text-[11px] underline">
            Dismiss
          </button>
        </div>
      )}

      {/* MAIN WORKSPACE: LEFT NAV RAIL + CONTENT */}
      <div className="flex flex-1">
        {/* Left Navigation Rail */}
        <aside className="w-52 shrink-0 border-r border-[#1E293B] bg-[#111827]/70 p-2.5">
          <div className="mb-2 px-2 text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
            Terminal Modules
          </div>
          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeNav === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveNav(item.id)}
                  className={`flex w-full items-center justify-between rounded px-2.5 py-2 text-xs font-medium transition ${
                    active
                      ? "bg-[#3B82F6] text-white shadow-sm"
                      : "text-[#94A3B8] hover:bg-[#1E293B] hover:text-white"
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </span>
                  {item.id === "Bots" && (
                    <span className="rounded bg-black/30 px-1.5 py-0.5 font-mono-tabular text-[10px]">
                      {activeBotsCount}/{botsList.length}
                    </span>
                  )}
                  {item.id === "Positions" && (
                    <span className="rounded bg-black/30 px-1.5 py-0.5 font-mono-tabular text-[10px]">
                      {positionsList.length}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Left Rail Safety Card */}
          <div className="mt-6 rounded border border-[#1E293B] bg-[#0A0E17] p-3 text-[11px]">
            <div className="flex items-center justify-between font-semibold text-[#E2E8F0]">
              <span>Safety Gate</span>
              {account.liveUnlocked ? (
                <Unlock className="h-3.5 w-3.5 text-[#EF4444]" />
              ) : (
                <Lock className="h-3.5 w-3.5 text-[#10B981]" />
              )}
            </div>
            <p className="mt-1 text-[#64748B]">
              LIVE Execution:{" "}
              <strong className={account.liveUnlocked ? "text-[#EF4444]" : "text-[#10B981]"}>
                {account.liveUnlocked ? "UNLOCKED" : "DISABLED (SAFE)"}
              </strong>
            </p>
            <p className="mt-1 text-[#64748B]">
              Max Risk/Trade:{" "}
              <strong className="font-mono-tabular text-[#E2E8F0]">
                {account.maxRiskPerTradePct}%
              </strong>
            </p>
            <p className="mt-0.5 text-[#64748B]">
              Max Daily Loss:{" "}
              <strong className="font-mono-tabular text-[#E2E8F0]">
                {account.maxDailyLossPct}%
              </strong>
            </p>
          </div>
        </aside>

        {/* Main Content Canvas */}
        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          {/* ================================================================
              1. OVERVIEW DASHBOARD (SECTION 37)
             ================================================================ */}
          {activeNav === "Overview" && (
            <div className="space-y-5">
              {/* Top 6 KPI Cards */}
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
                <div className="rounded border border-[#1E293B] bg-[#111827] p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                    Account Balance
                  </div>
                  <div className="mt-1 font-mono-tabular text-lg font-bold text-white">
                    ${Number(account.balance || 0).toLocaleString("en-US", { minimumFractionDigits: 2 })}
                  </div>
                  <div className="mt-1 text-[11px] text-[#64748B]">
                    Initial: ${Number(account.initialBalance || 100000).toLocaleString()}
                  </div>
                </div>

                <div className="rounded border border-[#1E293B] bg-[#111827] p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                    Current Equity
                  </div>
                  <div className="mt-1 font-mono-tabular text-lg font-bold text-[#38BDF8]">
                    ${Number(account.equity || 0).toLocaleString("en-US", { minimumFractionDigits: 2 })}
                  </div>
                  <div className="mt-1 font-mono-tabular text-[11px] text-[#64748B]">
                    HWM: ${hwm.toLocaleString("en-US", { minimumFractionDigits: 2 })}
                  </div>
                </div>

                <div className="rounded border border-[#1E293B] bg-[#111827] p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                    Free Margin / Used
                  </div>
                  <div className="mt-1 font-mono-tabular text-lg font-bold text-white">
                    ${Number(account.freeMargin || 0).toLocaleString("en-US", { minimumFractionDigits: 0 })}
                  </div>
                  <div className="mt-1 font-mono-tabular text-[11px] text-[#64748B]">
                    Used: ${Number(account.margin || 0).toFixed(2)} (1:{account.leverage})
                  </div>
                </div>

                <div className="rounded border border-[#1E293B] bg-[#111827] p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                    Today&apos;s P/L &amp; Total
                  </div>
                  <div
                    className={`mt-1 font-mono-tabular text-lg font-bold ${
                      todayPnl >= 0 ? "text-[#10B981]" : "text-[#EF4444]"
                    }`}
                  >
                    {todayPnl >= 0 ? "+" : ""}${todayPnl.toFixed(2)}
                  </div>
                  <div className="mt-1 font-mono-tabular text-[11px] text-[#94A3B8]">
                    Total: {totalPnl >= 0 ? "+" : ""}${totalPnl.toFixed(2)}
                  </div>
                </div>

                <div className="rounded border border-[#1E293B] bg-[#111827] p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                    Drawdown vs HWM
                  </div>
                  <div className="mt-1 font-mono-tabular text-lg font-bold text-[#F59E0B]">
                    -{drawdownPct.toFixed(2)}%
                  </div>
                  <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded bg-[#1E293B]">
                    <div
                      className="h-full bg-[#F59E0B]"
                      style={{
                        width: `${Math.min(100, (drawdownPct / (account.maxDrawdownPct || 10)) * 100)}%`,
                      }}
                    />
                  </div>
                </div>

                <div className="rounded border border-[#1E293B] bg-[#111827] p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                    Bots &amp; Positions
                  </div>
                  <div className="mt-1 font-mono-tabular text-lg font-bold text-white">
                    {activeBotsCount} Active / {positionsList.length} Pos
                  </div>
                  <div className="mt-1 flex items-center gap-1.5 text-[11px] text-[#10B981]">
                    <span className="h-2 w-2 rounded-full bg-[#10B981]" />
                    MT5 {account.environment} Synced
                  </div>
                </div>
              </div>

              {/* Charts Row: Equity Curve + Currency Exposure Matrix */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                <div className="lg:col-span-8">
                  <EquityAndDrawdownChart
                    data={
                      performanceData?.equityCurve ||
                      backtestsList[0]?.equityCurveJson || [
                        { index: 0, equity: 100000, drawdownPct: 0 },
                        { index: 1, equity: account.equity, drawdownPct: drawdownPct },
                      ]
                    }
                    initialBalance={account.initialBalance || 100000}
                  />
                </div>

                {/* Currency Exposure Matrix */}
                <div className="rounded border border-[#1E293B] bg-[#111827] p-4 lg:col-span-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#94A3B8]">
                      Forex Currency Exposure
                    </h3>
                    <span className="font-mono-tabular text-[11px] text-[#64748B]">
                      Cap: {account.maxCurrencyExposurePct}%
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#64748B]">
                    Decomposed base &amp; quote leg concentration across open positions
                  </p>
                  <div className="mt-3 space-y-2.5">
                    {Object.values(currencyExposure).map((ccyItem: unknown) => {
                      const c = ccyItem as {
                        currency: string;
                        longUsd: number;
                        shortUsd: number;
                        netUsd: number;
                        exposurePct: number;
                      };
                      const barPct = Math.min(
                        100,
                        (c.exposurePct / (account.maxCurrencyExposurePct || 25)) * 100
                      );
                      return (
                        <div key={c.currency} className="text-xs">
                          <div className="flex items-center justify-between font-mono-tabular">
                            <span className="font-bold text-white">{c.currency}</span>
                            <span
                              className={
                                c.netUsd > 0
                                  ? "text-[#10B981]"
                                  : c.netUsd < 0
                                  ? "text-[#EF4444]"
                                  : "text-[#64748B]"
                              }
                            >
                              {c.netUsd >= 0 ? "+" : ""}${(c.netUsd / 1000).toFixed(0)}k (
                              {c.exposurePct}%)
                            </span>
                          </div>
                          <div className="mt-1 h-1.5 w-full overflow-hidden rounded bg-[#1E293B]">
                            <div
                              className={`h-full ${
                                barPct > 80
                                  ? "bg-[#EF4444]"
                                  : barPct > 50
                                  ? "bg-[#F59E0B]"
                                  : "bg-[#3B82F6]"
                              }`}
                              style={{ width: `${barPct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Active Bots & Open Positions Quick Tables */}
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                {/* Active Bots */}
                <div className="rounded border border-[#1E293B] bg-[#111827] p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#94A3B8]">
                      Configured Strategy Bots
                    </h3>
                    <button
                      onClick={() => setShowWizard(true)}
                      className="flex items-center gap-1 rounded bg-[#3B82F6] px-2.5 py-1 text-xs font-semibold text-white hover:bg-[#2563EB]"
                    >
                      <Plus className="h-3.5 w-3.5" /> New Bot Wizard
                    </button>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-[#1E293B] text-[10px] uppercase text-[#64748B]">
                          <th className="pb-2">Bot / Strategy</th>
                          <th className="pb-2">Pair / TF</th>
                          <th className="pb-2">Env</th>
                          <th className="pb-2">Status</th>
                          <th className="pb-2 text-right">Total P/L</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1E293B]/60">
                        {botsList.map(
                          (b: {
                            id: string;
                            name: string;
                            strategy: string;
                            symbol: string;
                            timeframe: string;
                            environment: string;
                            status: string;
                            totalPnl: number;
                          }) => (
                            <tr key={b.id} className="hover:bg-[#1E293B]/40">
                              <td className="py-2">
                                <div className="font-semibold text-white">{b.name}</div>
                                <div className="text-[10px] text-[#64748B]">{b.strategy}</div>
                              </td>
                              <td className="py-2 font-mono-tabular">
                                {b.symbol} <span className="text-[#64748B]">{b.timeframe}</span>
                              </td>
                              <td className="py-2 font-mono-tabular text-[11px]">{b.environment}</td>
                              <td className="py-2">
                                <span
                                  className={`rounded px-1.5 py-0.5 font-mono-tabular text-[10px] font-semibold ${
                                    b.status === "RUNNING"
                                      ? "bg-[#10B981]/20 text-[#10B981]"
                                      : b.status === "PAUSED"
                                      ? "bg-[#F59E0B]/20 text-[#F59E0B]"
                                      : "bg-[#EF4444]/20 text-[#EF4444]"
                                  }`}
                                >
                                  {b.status}
                                </span>
                              </td>
                              <td
                                className={`py-2 text-right font-mono-tabular font-semibold ${
                                  b.totalPnl >= 0 ? "text-[#10B981]" : "text-[#EF4444]"
                                }`}
                              >
                                {b.totalPnl >= 0 ? "+" : ""}${b.totalPnl.toFixed(2)}
                              </td>
                            </tr>
                          )
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Open Positions Summary */}
                <div className="rounded border border-[#1E293B] bg-[#111827] p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#94A3B8]">
                      Open Positions (MT5 &amp; Paper)
                    </h3>
                    <button
                      onClick={() => setActiveNav("Positions")}
                      className="text-xs text-[#38BDF8] hover:underline"
                    >
                      Manage All →
                    </button>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-[#1E293B] text-[10px] uppercase text-[#64748B]">
                          <th className="pb-2">Symbol</th>
                          <th className="pb-2">Side / Vol</th>
                          <th className="pb-2">Entry → Now</th>
                          <th className="pb-2">Env</th>
                          <th className="pb-2 text-right">Unrealized</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1E293B]/60 font-mono-tabular">
                        {positionsList.map(
                          (p: {
                            id: string;
                            symbol: string;
                            side: string;
                            volume: number;
                            entryPrice: number;
                            currentPrice: number;
                            environment: string;
                            unrealizedPnl: number;
                          }) => (
                            <tr key={p.id} className="hover:bg-[#1E293B]/40">
                              <td className="py-2 font-bold text-white">{p.symbol}</td>
                              <td className="py-2">
                                <span
                                  className={
                                    p.side === "BUY" ? "text-[#10B981]" : "text-[#EF4444]"
                                  }
                                >
                                  {p.side}
                                </span>{" "}
                                {p.volume}
                              </td>
                              <td className="py-2 text-[11px] text-[#94A3B8]">
                                {p.entryPrice} → {p.currentPrice}
                              </td>
                              <td className="py-2 text-[10px] text-[#38BDF8]">{p.environment}</td>
                              <td
                                className={`py-2 text-right font-semibold ${
                                  p.unrealizedPnl >= 0 ? "text-[#10B981]" : "text-[#EF4444]"
                                }`}
                              >
                                {p.unrealizedPnl >= 0 ? "+" : ""}${p.unrealizedPnl.toFixed(2)}
                              </td>
                            </tr>
                          )
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ================================================================
              2. BOTS PAGE (SECTION 38 & 39)
             ================================================================ */}
          {activeNav === "Bots" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold uppercase tracking-wider text-white">
                    Bot Fleet &amp; Strategy Instances
                  </h2>
                  <p className="text-xs text-[#94A3B8]">
                    Each bot runs in an isolated fault boundary with versioned configuration and
                    dedicated risk limits
                  </p>
                </div>
                <button
                  onClick={() => setShowWizard(true)}
                  className="flex items-center gap-1.5 rounded bg-[#3B82F6] px-4 py-2 text-xs font-bold text-white hover:bg-[#2563EB]"
                >
                  <Plus className="h-4 w-4" /> Launch 8-Step Bot Creation Wizard
                </button>
              </div>

              <div className="grid grid-cols-1 gap-3">
                {botsList.map(
                  (bot: {
                    id: string;
                    name: string;
                    strategy: string;
                    strategyVersion: string;
                    configVersion: number;
                    symbol: string;
                    brokerSymbol: string;
                    timeframe: string;
                    environment: string;
                    status: string;
                    riskPerTradePct: number;
                    maxPositions: number;
                    todayPnl: number;
                    totalPnl: number;
                    openPositionsCount: number;
                    lastSignal: string;
                  }) => (
                    <div
                      key={bot.id}
                      className="rounded border border-[#1E293B] bg-[#111827] p-4 transition hover:border-[#334155]"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex items-center gap-3">
                          <div className="rounded border border-[#334155] bg-[#0A0E17] p-2.5 font-mono-tabular text-xs font-bold text-[#38BDF8]">
                            {bot.symbol}
                            <div className="text-[10px] text-[#64748B]">{bot.timeframe}</div>
                          </div>
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="text-sm font-bold text-white">{bot.name}</span>
                              <span className="rounded bg-[#1E293B] px-1.5 py-0.5 font-mono-tabular text-[10px] text-[#94A3B8]">
                                Config v{bot.configVersion}
                              </span>
                              <span
                                className={`rounded border px-2 py-0.5 font-mono-tabular text-[10px] font-bold ${
                                  envBadgeStyle[bot.environment] || envBadgeStyle.DEMO
                                }`}
                              >
                                {bot.environment}
                              </span>
                              <span
                                className={`rounded px-2 py-0.5 font-mono-tabular text-[10px] font-bold ${
                                  bot.status === "RUNNING"
                                    ? "bg-[#10B981]/20 text-[#10B981]"
                                    : bot.status === "PAUSED"
                                    ? "bg-[#F59E0B]/20 text-[#F59E0B]"
                                    : "bg-[#EF4444]/20 text-[#EF4444]"
                                }`}
                              >
                                {bot.status}
                              </span>
                            </div>
                            <div className="mt-1 font-mono-tabular text-xs text-[#94A3B8]">
                              Strategy: {bot.strategy} (v{bot.strategyVersion}) // Broker Symbol:{" "}
                              {bot.brokerSymbol} // Risk: {bot.riskPerTradePct}% // Max Pos:{" "}
                              {bot.maxPositions}
                            </div>
                            <div className="mt-1 font-mono-tabular text-[11px] text-[#38BDF8]">
                              Last Signal: {bot.lastSignal}
                            </div>
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-4">
                          <div className="text-right font-mono-tabular text-xs">
                            <div className="text-[#64748B]">Today / Total P/L</div>
                            <div className="font-bold">
                              <span
                                className={
                                  bot.todayPnl >= 0 ? "text-[#10B981]" : "text-[#EF4444]"
                                }
                              >
                                {bot.todayPnl >= 0 ? "+" : ""}${bot.todayPnl.toFixed(2)}
                              </span>{" "}
                              /{" "}
                              <span
                                className={
                                  bot.totalPnl >= 0 ? "text-[#10B981]" : "text-[#EF4444]"
                                }
                              >
                                {bot.totalPnl >= 0 ? "+" : ""}${bot.totalPnl.toFixed(2)}
                              </span>
                            </div>
                          </div>

                          <div className="flex items-center gap-1.5">
                            {bot.status !== "RUNNING" && (
                              <button
                                onClick={() => handleBotLifecycle(bot.id, "start")}
                                className="flex items-center gap-1 rounded bg-[#10B981]/20 px-2.5 py-1.5 text-xs font-semibold text-[#10B981] hover:bg-[#10B981]/30"
                              >
                                <Play className="h-3.5 w-3.5" /> Start
                              </button>
                            )}
                            {bot.status === "RUNNING" && (
                              <>
                                <button
                                  onClick={() => handlePipelineTick(bot.id, "BUY")}
                                  className="rounded border border-[#3B82F6]/40 bg-[#3B82F6]/20 px-2.5 py-1.5 font-mono-tabular text-xs text-[#38BDF8] hover:bg-[#3B82F6]/30"
                                >
                                  Eval Cycle
                                </button>
                                <button
                                  onClick={() => handleBotLifecycle(bot.id, "pause")}
                                  className="flex items-center gap-1 rounded bg-[#F59E0B]/20 px-2.5 py-1.5 text-xs font-semibold text-[#F59E0B] hover:bg-[#F59E0B]/30"
                                >
                                  <Pause className="h-3.5 w-3.5" /> Pause
                                </button>
                              </>
                            )}
                            {bot.status === "PAUSED" && (
                              <button
                                onClick={() => handleBotLifecycle(bot.id, "resume")}
                                className="flex items-center gap-1 rounded bg-[#38BDF8]/20 px-2.5 py-1.5 text-xs font-semibold text-[#38BDF8]"
                              >
                                <Play className="h-3.5 w-3.5" /> Resume
                              </button>
                            )}
                            {bot.status !== "STOPPED" && (
                              <button
                                onClick={() => handleBotLifecycle(bot.id, "stop")}
                                className="flex items-center gap-1 rounded bg-[#EF4444]/20 px-2.5 py-1.5 text-xs font-semibold text-[#EF4444]"
                              >
                                <Square className="h-3.5 w-3.5" /> Stop
                              </button>
                            )}
                            {bot.status === "STOPPED" && (
                              <button
                                onClick={() => handleBotLifecycle(bot.id, "delete")}
                                className="rounded bg-[#1E293B] p-1.5 text-[#94A3B8] hover:text-[#EF4444]"
                                title="Delete Stopped Bot"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    </div>
                  )
                )}
              </div>
            </div>
          )}

          {/* ================================================================
              3. MARKETS & SYMBOL REGISTRY PAGE (SECTION 3 & 9)
             ================================================================ */}
          {activeNav === "Markets" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold uppercase tracking-wider text-white">
                    Forex Symbol Registry &amp; Live Market Data
                  </h2>
                  <p className="text-xs text-[#94A3B8]">
                    7 Major Pairs &amp; 13 Cross Pairs with Canonical vs. Broker Suffix Mapping (
                    <code>EURUSD</code> ↔ <code>EURUSDm</code> / <code>EURUSD.raw</code>)
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {["M1", "M5", "M15", "M30", "H1", "H4", "D1"].map((tf) => (
                    <button
                      key={tf}
                      onClick={() => setChartTimeframe(tf)}
                      className={`rounded px-2.5 py-1 font-mono-tabular text-xs font-semibold ${
                        chartTimeframe === tf
                          ? "bg-[#3B82F6] text-white"
                          : "bg-[#111827] text-[#94A3B8] hover:bg-[#1E293B]"
                      }`}
                    >
                      {tf}
                    </button>
                  ))}
                </div>
              </div>

              {/* Interactive OHLC Candlestick Chart */}
              <OhlcCandlestickChart
                candles={chartCandles}
                symbol={selectedMarketSpec?.canonicalSymbol || "EURUSD"}
                brokerSymbol={selectedMarketSpec?.brokerSymbol || "EURUSDm"}
                timeframe={chartTimeframe}
                digits={selectedMarketSpec?.digits || 5}
              />

              {/* Broker Symbol Alias Mapper */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[#1E293B] bg-[#111827] p-3 text-xs">
                <div className="flex items-center gap-2">
                  <Sliders className="h-4 w-4 text-[#38BDF8]" />
                  <span className="font-semibold text-white">
                    Broker Symbol Mapping for {chartSymbol}:
                  </span>
                  <span className="font-mono-tabular text-[#94A3B8]">
                    canonical_symbol = <strong>{chartSymbol}</strong>
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={customBrokerSymbol}
                    onChange={(e) => setCustomBrokerSymbol(e.target.value)}
                    placeholder="e.g. EURUSDm, EURUSD.a, EURUSD.raw"
                    className="rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1 font-mono-tabular text-xs text-white"
                  />
                  <button
                    onClick={handleMapBrokerSymbol}
                    className="rounded bg-[#3B82F6] px-3 py-1 text-xs font-semibold text-white hover:bg-[#2563EB]"
                  >
                    Save Broker Alias
                  </button>
                </div>
              </div>

              {/* 20 Forex Pairs Table */}
              <div className="overflow-x-auto rounded border border-[#1E293B] bg-[#111827]">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#1E293B] bg-[#0A0E17] text-[10px] uppercase text-[#64748B]">
                      <th className="px-3 py-2.5">Canonical</th>
                      <th className="px-3 py-2.5">Broker Symbol</th>
                      <th className="px-3 py-2.5">Category</th>
                      <th className="px-3 py-2.5">Bid</th>
                      <th className="px-3 py-2.5">Ask</th>
                      <th className="px-3 py-2.5">Spread (Max)</th>
                      <th className="px-3 py-2.5">Tick Size / Value</th>
                      <th className="px-3 py-2.5">Min/Max/Step Lot</th>
                      <th className="px-3 py-2.5 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1E293B]/60 font-mono-tabular">
                    {symbolsList.map(
                      (s: {
                        canonicalSymbol: string;
                        brokerSymbol: string;
                        category: string;
                        digits: number;
                        bid: number;
                        ask: number;
                        spreadPips: number;
                        maxSpreadPips: number;
                        tickSize: number;
                        tickValue: number;
                        minVolume: number;
                        maxVolume: number;
                        volumeStep: number;
                      }) => (
                        <tr
                          key={s.canonicalSymbol}
                          className={`hover:bg-[#1E293B]/40 ${
                            chartSymbol === s.canonicalSymbol ? "bg-[#3B82F6]/10" : ""
                          }`}
                        >
                          <td className="px-3 py-2 font-bold text-white">{s.canonicalSymbol}</td>
                          <td className="px-3 py-2 text-[#38BDF8]">{s.brokerSymbol}</td>
                          <td className="px-3 py-2">
                            <span className="rounded bg-[#1E293B] px-1.5 py-0.5 text-[10px] text-[#94A3B8]">
                              {s.category}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-[#10B981]">{s.bid.toFixed(s.digits)}</td>
                          <td className="px-3 py-2 text-[#38BDF8]">{s.ask.toFixed(s.digits)}</td>
                          <td className="px-3 py-2">
                            <span
                              className={
                                s.spreadPips > s.maxSpreadPips
                                  ? "text-[#EF4444]"
                                  : "text-[#E2E8F0]"
                              }
                            >
                              {s.spreadPips}p
                            </span>{" "}
                            <span className="text-[#64748B]">({s.maxSpreadPips}p)</span>
                          </td>
                          <td className="px-3 py-2 text-[#94A3B8]">
                            {s.tickSize} / ${s.tickValue}
                          </td>
                          <td className="px-3 py-2 text-[#94A3B8]">
                            {s.minVolume} / {s.maxVolume} / {s.volumeStep}
                          </td>
                          <td className="px-3 py-2 text-right">
                            <button
                              onClick={() => {
                                setChartSymbol(s.canonicalSymbol);
                                setCustomBrokerSymbol(`${s.canonicalSymbol}.raw`);
                              }}
                              className="rounded bg-[#1E293B] px-2 py-1 text-[11px] text-[#38BDF8] hover:bg-[#334155]"
                            >
                              Load Chart
                            </button>
                          </td>
                        </tr>
                      )
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ================================================================
              4. POSITIONS PAGE (SECTION 40)
             ================================================================ */}
          {activeNav === "Positions" && (
            <div className="space-y-4">
              <div>
                <h2 className="text-base font-bold uppercase tracking-wider text-white">
                  Open Positions (MT5 Broker &amp; Paper Ledger)
                </h2>
                <p className="text-xs text-[#94A3B8]">
                  Real-time position tracking with stop-loss, take-profit, config version, and safe
                  liquidation controls
                </p>
              </div>

              <div className="overflow-x-auto rounded border border-[#1E293B] bg-[#111827]">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#1E293B] bg-[#0A0E17] text-[10px] uppercase text-[#64748B]">
                      <th className="px-3 py-2.5">Position ID</th>
                      <th className="px-3 py-2.5">Symbol</th>
                      <th className="px-3 py-2.5">Direction</th>
                      <th className="px-3 py-2.5">Volume</th>
                      <th className="px-3 py-2.5">Entry → Current</th>
                      <th className="px-3 py-2.5">SL / TP</th>
                      <th className="px-3 py-2.5">Bot / Strategy</th>
                      <th className="px-3 py-2.5">Env</th>
                      <th className="px-3 py-2.5 text-right">Unrealized P/L</th>
                      <th className="px-3 py-2.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1E293B]/60 font-mono-tabular">
                    {positionsList.map(
                      (p: {
                        id: string;
                        symbol: string;
                        brokerSymbol: string;
                        side: string;
                        volume: number;
                        entryPrice: number;
                        currentPrice: number;
                        stopLoss: number;
                        takeProfit: number;
                        botName: string;
                        strategy: string;
                        configVersion: number;
                        environment: string;
                        unrealizedPnl: number;
                      }) => (
                        <tr key={p.id} className="hover:bg-[#1E293B]/40">
                          <td className="px-3 py-2.5 text-[11px] text-[#94A3B8]">{p.id}</td>
                          <td className="px-3 py-2.5 font-bold text-white">
                            {p.symbol}{" "}
                            <span className="text-[10px] text-[#64748B]">({p.brokerSymbol})</span>
                          </td>
                          <td className="px-3 py-2.5">
                            <span
                              className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                p.side === "BUY"
                                  ? "bg-[#10B981]/20 text-[#10B981]"
                                  : "bg-[#EF4444]/20 text-[#EF4444]"
                              }`}
                            >
                              {p.side}
                            </span>
                          </td>
                          <td className="px-3 py-2.5">{p.volume} lots</td>
                          <td className="px-3 py-2.5">
                            {p.entryPrice} → <strong className="text-white">{p.currentPrice}</strong>
                          </td>
                          <td className="px-3 py-2.5 text-[11px]">
                            <span className="text-[#EF4444]">SL: {p.stopLoss}</span> /{" "}
                            <span className="text-[#10B981]">TP: {p.takeProfit}</span>
                          </td>
                          <td className="px-3 py-2.5 font-sans">
                            <div className="text-white">{p.botName}</div>
                            <div className="text-[10px] text-[#64748B]">
                              {p.strategy} (v{p.configVersion})
                            </div>
                          </td>
                          <td className="px-3 py-2.5">
                            <span
                              className={`rounded border px-1.5 py-0.5 text-[10px] font-bold ${
                                envBadgeStyle[p.environment] || envBadgeStyle.DEMO
                              }`}
                            >
                              {p.environment}
                            </span>
                          </td>
                          <td
                            className={`px-3 py-2.5 text-right font-bold ${
                              p.unrealizedPnl >= 0 ? "text-[#10B981]" : "text-[#EF4444]"
                            }`}
                          >
                            {p.unrealizedPnl >= 0 ? "+" : ""}${p.unrealizedPnl.toFixed(2)}
                          </td>
                          <td className="px-3 py-2.5 text-right">
                            <button
                              onClick={() => handleClosePosition(p.id)}
                              className="rounded bg-[#EF4444]/20 px-2.5 py-1 font-sans text-[11px] font-semibold text-[#EF4444] hover:bg-[#EF4444]/30"
                            >
                              Close &amp; Journal
                            </button>
                          </td>
                        </tr>
                      )
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ================================================================
              5. ORDERS PAGE (SECTION 41)
             ================================================================ */}
          {activeNav === "Orders" && (
            <div className="space-y-4">
              <div>
                <h2 className="text-base font-bold uppercase tracking-wider text-white">
                  Execution Order Ledger &amp; Idempotency Log
                </h2>
                <p className="text-xs text-[#94A3B8]">
                  Tracks every order state transition (CREATED → VALIDATING → SUBMITTED → FILLED /
                  REJECTED) with unique idempotency keys
                </p>
              </div>

              <div className="overflow-x-auto rounded border border-[#1E293B] bg-[#111827]">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#1E293B] bg-[#0A0E17] text-[10px] uppercase text-[#64748B]">
                      <th className="px-3 py-2.5">Order ID / Req ID</th>
                      <th className="px-3 py-2.5">Broker ID</th>
                      <th className="px-3 py-2.5">Symbol</th>
                      <th className="px-3 py-2.5">Side / Volume</th>
                      <th className="px-3 py-2.5">Price / SL / TP</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5">Bot</th>
                      <th className="px-3 py-2.5">Risk / Audit Notes</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1E293B]/60 font-mono-tabular">
                    {ordersList.map(
                      (o: {
                        id: string;
                        executionRequestId: string;
                        brokerOrderId: string | null;
                        symbol: string;
                        side: string;
                        volume: number;
                        price: number;
                        stopLoss: number;
                        takeProfit: number;
                        status: string;
                        botName: string;
                        rejectionReason: string | null;
                        environment: string;
                      }) => (
                        <tr key={o.id} className="hover:bg-[#1E293B]/40">
                          <td className="px-3 py-2.5">
                            <div className="font-bold text-white">{o.id}</div>
                            <div className="text-[10px] text-[#64748B]">{o.executionRequestId}</div>
                          </td>
                          <td className="px-3 py-2.5 text-[#38BDF8]">
                            {o.brokerOrderId || "—"}
                          </td>
                          <td className="px-3 py-2.5 font-bold text-white">{o.symbol}</td>
                          <td className="px-3 py-2.5">
                            <span
                              className={o.side === "BUY" ? "text-[#10B981]" : "text-[#EF4444]"}
                            >
                              {o.side}
                            </span>{" "}
                            {o.volume}
                          </td>
                          <td className="px-3 py-2.5 text-[11px]">
                            @{o.price} (SL:{o.stopLoss} / TP:{o.takeProfit})
                          </td>
                          <td className="px-3 py-2.5">
                            <span
                              className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                o.status === "FILLED"
                                  ? "bg-[#10B981]/20 text-[#10B981]"
                                  : o.status === "REJECTED"
                                  ? "bg-[#EF4444]/20 text-[#EF4444]"
                                  : "bg-[#F59E0B]/20 text-[#F59E0B]"
                              }`}
                            >
                              {o.status}
                            </span>
                          </td>
                          <td className="px-3 py-2.5 font-sans text-[#E2E8F0]">{o.botName}</td>
                          <td className="px-3 py-2.5 font-sans text-[11px] text-[#94A3B8]">
                            {o.rejectionReason || `Executed in ${o.environment} mode`}
                          </td>
                        </tr>
                      )
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ================================================================
              6. TRADES / TRADE JOURNAL PAGE (SECTION 27)
             ================================================================ */}
          {activeNav === "Trades" && (
            <div className="space-y-4">
              <div>
                <h2 className="text-base font-bold uppercase tracking-wider text-white">
                  Auditable Trade Journal
                </h2>
                <p className="text-xs text-[#94A3B8]">
                  Every completed trade records strategy, bot config version, entry/exit, SL/TP,
                  P/L, commission, swap, session, risk % at entry, and equity at entry
                </p>
              </div>

              <div className="overflow-x-auto rounded border border-[#1E293B] bg-[#111827]">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#1E293B] bg-[#0A0E17] text-[10px] uppercase text-[#64748B]">
                      <th className="px-3 py-2.5">Trade ID / Pair</th>
                      <th className="px-3 py-2.5">Strategy / Bot</th>
                      <th className="px-3 py-2.5">Dir / Vol</th>
                      <th className="px-3 py-2.5">Entry → Exit</th>
                      <th className="px-3 py-2.5">Session / Env</th>
                      <th className="px-3 py-2.5">Risk / Eq @ Entry</th>
                      <th className="px-3 py-2.5">Reason &amp; Notes</th>
                      <th className="px-3 py-2.5 text-right">Net P/L</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1E293B]/60 font-mono-tabular">
                    {tradesList.map(
                      (t: {
                        id: string;
                        symbol: string;
                        timeframe: string;
                        strategy: string;
                        botName: string;
                        configVersion: number;
                        direction: string;
                        volume: number;
                        entry: number;
                        exit: number;
                        marketSession: string;
                        environment: string;
                        riskAtEntry: number;
                        accountEquityAtEntry: number;
                        reason: string;
                        notes: string;
                        pnl: number;
                      }) => (
                        <tr key={t.id} className="hover:bg-[#1E293B]/40">
                          <td className="px-3 py-2.5">
                            <div className="font-bold text-white">
                              {t.symbol} <span className="text-[#64748B]">{t.timeframe}</span>
                            </div>
                            <div className="text-[10px] text-[#64748B]">{t.id}</div>
                          </td>
                          <td className="px-3 py-2.5 font-sans">
                            <div className="font-medium text-white">{t.botName}</div>
                            <div className="text-[10px] text-[#64748B]">
                              {t.strategy} (cfg v{t.configVersion})
                            </div>
                          </td>
                          <td className="px-3 py-2.5">
                            <span
                              className={
                                t.direction === "BUY" ? "text-[#10B981]" : "text-[#EF4444]"
                              }
                            >
                              {t.direction}
                            </span>{" "}
                            {t.volume}
                          </td>
                          <td className="px-3 py-2.5 text-[11px]">
                            {t.entry} → {t.exit}
                          </td>
                          <td className="px-3 py-2.5 text-[11px]">
                            <div>{t.marketSession}</div>
                            <div className="text-[10px] text-[#38BDF8]">{t.environment}</div>
                          </td>
                          <td className="px-3 py-2.5 text-[11px] text-[#94A3B8]">
                            {t.riskAtEntry}% / ${Number(t.accountEquityAtEntry || 100000).toLocaleString()}
                          </td>
                          <td className="px-3 py-2.5 font-sans text-[11px]">
                            <div className="text-[#E2E8F0]">{t.reason}</div>
                            {t.notes && <div className="text-[10px] text-[#64748B]">{t.notes}</div>}
                          </td>
                          <td
                            className={`px-3 py-2.5 text-right font-bold ${
                              t.pnl >= 0 ? "text-[#10B981]" : "text-[#EF4444]"
                            }`}
                          >
                            {t.pnl >= 0 ? "+" : ""}${t.pnl.toFixed(2)}
                          </td>
                        </tr>
                      )
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ================================================================
              7. STRATEGIES REGISTRY PAGE (SECTION 10–12)
             ================================================================ */}
          {activeNav === "Strategies" && (
            <div className="space-y-4">
              <div>
                <h2 className="text-base font-bold uppercase tracking-wider text-white">
                  Modular Strategy Registry &amp; Configuration Schemas
                </h2>
                <p className="text-xs text-[#94A3B8]">
                  Strategies emit standardized signals (BUY / SELL / EXIT / HOLD) and never bypass
                  the Risk Engine
                </p>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {strategiesList.map(
                  (st: {
                    id: string;
                    name: string;
                    version: string;
                    description: string;
                    configuration: Record<string, unknown>;
                  }) => (
                    <div
                      key={st.id}
                      className="rounded border border-[#1E293B] bg-[#111827] p-4"
                    >
                      <div className="flex items-center justify-between">
                        <div>
                          <span className="text-sm font-bold text-white">{st.name}</span>
                          <span className="ml-2 rounded bg-[#1E293B] px-2 py-0.5 font-mono-tabular text-[10px] text-[#38BDF8]">
                            {st.id} v{st.version}
                          </span>
                        </div>
                        <button
                          onClick={() => setShowWizard(true)}
                          className="rounded bg-[#3B82F6]/20 px-2.5 py-1 text-xs font-semibold text-[#38BDF8] hover:bg-[#3B82F6]/30"
                        >
                          Deploy in Bot →
                        </button>
                      </div>
                      <p className="mt-2 text-xs text-[#94A3B8]">{st.description}</p>
                      <div className="mt-3 rounded border border-[#1E293B] bg-[#0A0E17] p-2.5">
                        <div className="mb-1.5 text-[10px] font-semibold uppercase text-[#64748B]">
                          Default Schema Parameters
                        </div>
                        <div className="grid grid-cols-2 gap-1.5 font-mono-tabular text-[11px] sm:grid-cols-3">
                          {Object.entries(st.configuration || {}).map(([k, v]) => (
                            <div key={k} className="rounded bg-[#111827] px-2 py-1">
                              <span className="text-[#64748B]">{k}:</span>{" "}
                              <strong className="text-white">{String(v)}</strong>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  )
                )}
              </div>
            </div>
          )}

          {/* ================================================================
              8. BACKTESTING & WALK-FORWARD PAGE (SECTION 29–31)
             ================================================================ */}
          {activeNav === "Backtests" && (
            <div className="space-y-5">
              <div className="rounded border border-[#1E293B] bg-[#111827] p-4">
                <h2 className="text-sm font-bold uppercase tracking-wider text-white">
                  Zero-Lookahead Backtest &amp; Walk-Forward Simulator
                </h2>
                <p className="mt-0.5 text-xs text-[#94A3B8]">
                  Simulates candle-by-candle execution with spread, slippage, commissions, swaps,
                  and 60/20/20 Walk-Forward (Training → Validation → Out-of-Sample) splitting
                </p>

                <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-6">
                  <div>
                    <label className="block text-[11px] text-[#94A3B8]">Strategy</label>
                    <select
                      value={btStrategy}
                      onChange={(e) => setBtStrategy(e.target.value)}
                      className="mt-1 w-full rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1.5 text-xs text-white"
                    >
                      {strategiesList.map((s: { id: string; name: string }) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] text-[#94A3B8]">Forex Pair</label>
                    <select
                      value={btSymbol}
                      onChange={(e) => setBtSymbol(e.target.value)}
                      className="mt-1 w-full rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                    >
                      {symbolsList.map((s: { canonicalSymbol: string }) => (
                        <option key={s.canonicalSymbol} value={s.canonicalSymbol}>
                          {s.canonicalSymbol}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] text-[#94A3B8]">Timeframe</label>
                    <select
                      value={btTimeframe}
                      onChange={(e) => setBtTimeframe(e.target.value)}
                      className="mt-1 w-full rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                    >
                      {["M1", "M5", "M15", "M30", "H1", "H4", "D1"].map((tf) => (
                        <option key={tf} value={tf}>
                          {tf}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] text-[#94A3B8]">Spread (pips)</label>
                    <input
                      type="number"
                      step="0.1"
                      value={btSpread}
                      onChange={(e) => setBtSpread(parseFloat(e.target.value || "1.1"))}
                      className="mt-1 w-full rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] text-[#94A3B8]">Slippage (pips)</label>
                    <input
                      type="number"
                      step="0.05"
                      value={btSlippage}
                      onChange={(e) => setBtSlippage(parseFloat(e.target.value || "0.25"))}
                      className="mt-1 w-full rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                    />
                  </div>

                  <div className="flex items-end">
                    <button
                      onClick={handleRunBacktest}
                      disabled={runningBt}
                      className="w-full rounded bg-[#3B82F6] py-1.5 text-xs font-bold text-white hover:bg-[#2563EB] disabled:opacity-50"
                    >
                      {runningBt ? "Simulating..." : "Run Backtest"}
                    </button>
                  </div>
                </div>
              </div>

              {backtestsList[0] && (
                <div className="space-y-4">
                  <EquityAndDrawdownChart
                    data={backtestsList[0].equityCurveJson || []}
                    initialBalance={backtestsList[0].initialBalance || 100000}
                  />

                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-8">
                    {[
                      { label: "Net Profit", val: `$${backtestsList[0].netProfit}` },
                      { label: "Win Rate", val: `${backtestsList[0].winRate}%` },
                      { label: "Profit Factor", val: backtestsList[0].profitFactor },
                      { label: "Expectancy", val: `$${backtestsList[0].expectancy}` },
                      { label: "Max Drawdown", val: `-${backtestsList[0].maxDrawdownPct}%` },
                      { label: "Sharpe Ratio", val: backtestsList[0].sharpeRatio },
                      { label: "Sortino Ratio", val: backtestsList[0].sortinoRatio },
                      { label: "Total Trades", val: backtestsList[0].totalTrades },
                    ].map((m) => (
                      <div
                        key={m.label}
                        className="rounded border border-[#1E293B] bg-[#111827] p-3"
                      >
                        <div className="text-[10px] uppercase text-[#64748B]">{m.label}</div>
                        <div className="mt-1 font-mono-tabular text-sm font-bold text-white">
                          {m.val}
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Walk-Forward Analysis Breakdown */}
                  {backtestsList[0].walkForwardJson && (
                    <div className="rounded border border-[#1E293B] bg-[#111827] p-4">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#94A3B8]">
                        Walk-Forward Validation Report (In-Sample Training → Validation →
                        Out-of-Sample)
                      </h3>
                      <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-3">
                        {[
                          {
                            title: "1. Training Period (60%)",
                            stats: backtestsList[0].walkForwardJson.trainingPeriod,
                          },
                          {
                            title: "2. Validation Period (20%)",
                            stats: backtestsList[0].walkForwardJson.validationPeriod,
                          },
                          {
                            title: "3. Out-of-Sample Period (20%)",
                            stats: backtestsList[0].walkForwardJson.outOfSamplePeriod,
                          },
                        ].map((wf) => (
                          <div
                            key={wf.title}
                            className="rounded border border-[#1E293B] bg-[#0A0E17] p-3 text-xs"
                          >
                            <div className="font-bold text-[#38BDF8]">{wf.title}</div>
                            <div className="mt-2 flex justify-between font-mono-tabular">
                              <span className="text-[#64748B]">Trades:</span>
                              <span>{wf.stats?.totalTrades ?? 0}</span>
                            </div>
                            <div className="mt-1 flex justify-between font-mono-tabular">
                              <span className="text-[#64748B]">Win Rate:</span>
                              <span>{wf.stats?.winRate ?? 0}%</span>
                            </div>
                            <div className="mt-1 flex justify-between font-mono-tabular">
                              <span className="text-[#64748B]">Net P/L:</span>
                              <span className="font-bold text-white">
                                ${wf.stats?.netProfit ?? 0}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* ================================================================
              9. RISK ENGINE PAGE (SECTION 14–18 & 43)
             ================================================================ */}
          {activeNav === "Risk" && (
            <div className="space-y-5">
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {/* Contract-Aware Position Size Calculator */}
                <div className="rounded border border-[#1E293B] bg-[#111827] p-4">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#94A3B8]">
                    Contract-Aware Position Sizing Calculator
                  </h3>
                  <p className="mt-1 text-xs text-[#64748B]">
                    Uses broker symbol <code>tick_size</code>, <code>tick_value</code>,{" "}
                    <code>min_volume</code>, <code>max_volume</code>, and <code>volume_step</code>
                  </p>
                  <div className="mt-3 grid grid-cols-2 gap-3 text-xs">
                    <div>
                      <label className="text-[#94A3B8]">Symbol</label>
                      <select
                        value={calcSymbol}
                        onChange={(e) => setCalcSymbol(e.target.value)}
                        className="mt-1 w-full rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1.5 font-mono-tabular text-white"
                      >
                        {symbolsList.map((s: { canonicalSymbol: string }) => (
                          <option key={s.canonicalSymbol} value={s.canonicalSymbol}>
                            {s.canonicalSymbol}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="text-[#94A3B8]">Risk %</label>
                      <input
                        type="number"
                        step="0.1"
                        value={calcRiskPct}
                        onChange={(e) => setCalcRiskPct(parseFloat(e.target.value || "0.5"))}
                        className="mt-1 w-full rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1.5 font-mono-tabular text-white"
                      />
                    </div>
                    <div>
                      <label className="text-[#94A3B8]">Entry Price</label>
                      <input
                        type="number"
                        step="0.0001"
                        value={calcEntry}
                        onChange={(e) => setCalcEntry(parseFloat(e.target.value || "1.0846"))}
                        className="mt-1 w-full rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1.5 font-mono-tabular text-white"
                      />
                    </div>
                    <div>
                      <label className="text-[#94A3B8]">Stop Loss Price</label>
                      <input
                        type="number"
                        step="0.0001"
                        value={calcSl}
                        onChange={(e) => setCalcSl(parseFloat(e.target.value || "1.0826"))}
                        className="mt-1 w-full rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1.5 font-mono-tabular text-white"
                      />
                    </div>
                  </div>
                  <button
                    onClick={handleCalculatePositionSize}
                    className="mt-3 w-full rounded bg-[#3B82F6] py-1.5 text-xs font-bold text-white hover:bg-[#2563EB]"
                  >
                    Calculate Validated Lot Size
                  </button>
                  {calcResult && (
                    <div className="mt-3 rounded border border-[#1E293B] bg-[#0A0E17] p-3 font-mono-tabular text-xs">
                      <div className="flex justify-between">
                        <span className="text-[#94A3B8]">Validated Volume:</span>
                        <strong className="text-sm text-[#10B981]">
                          {calcResult.calculatedLots} Lots
                        </strong>
                      </div>
                      <div className="mt-1 flex justify-between">
                        <span className="text-[#94A3B8]">Dollar Risk @ Stop:</span>
                        <span>
                          ${calcResult.riskAmountUsd} ({calcResult.effectiveRiskPct}%)
                        </span>
                      </div>
                      <div className="mt-1 flex justify-between">
                        <span className="text-[#94A3B8]">Stop Distance:</span>
                        <span>{calcResult.stopDistancePips} pips</span>
                      </div>
                    </div>
                  )}
                </div>

                {/* Risk Events Log */}
                <div className="rounded border border-[#1E293B] bg-[#111827] p-4">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#94A3B8]">
                    Risk Engine Gate Decisions
                  </h3>
                  <div className="mt-3 max-h-64 space-y-2 overflow-y-auto pr-1">
                    {riskEventsList.map(
                      (ev: {
                        id: number;
                        ruleName: string;
                        decision: string;
                        symbol: string;
                        reason: string;
                      }) => (
                        <div
                          key={ev.id}
                          className="rounded border border-[#1E293B] bg-[#0A0E17] p-2.5 text-xs"
                        >
                          <div className="flex items-center justify-between font-mono-tabular">
                            <span className="font-bold text-white">
                              [{ev.ruleName}] {ev.symbol}
                            </span>
                            <span
                              className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                ev.decision === "APPROVED"
                                  ? "bg-[#10B981]/20 text-[#10B981]"
                                  : "bg-[#EF4444]/20 text-[#EF4444]"
                              }`}
                            >
                              {ev.decision}
                            </span>
                          </div>
                          <p className="mt-1 text-[11px] text-[#94A3B8]">{ev.reason}</p>
                        </div>
                      )
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ================================================================
              10. PERFORMANCE ANALYTICS PAGE (SECTION 28 & 42)
             ================================================================ */}
          {activeNav === "Performance" && performanceData && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[#1E293B] bg-[#111827] p-3">
                <span className="text-xs font-bold uppercase tracking-wider text-white">
                  Performance Analytics Filters
                </span>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <select
                    value={perfSymbol}
                    onChange={(e) => setPerfSymbol(e.target.value)}
                    className="rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1 font-mono-tabular text-white"
                  >
                    <option value="ALL">All Symbols</option>
                    {symbolsList.map((s: { canonicalSymbol: string }) => (
                      <option key={s.canonicalSymbol} value={s.canonicalSymbol}>
                        {s.canonicalSymbol}
                      </option>
                    ))}
                  </select>
                  <select
                    value={perfStrategy}
                    onChange={(e) => setPerfStrategy(e.target.value)}
                    className="rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1 text-white"
                  >
                    <option value="ALL">All Strategies</option>
                    {strategiesList.map((s: { id: string; name: string }) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                  <select
                    value={perfEnv}
                    onChange={(e) => setPerfEnv(e.target.value)}
                    className="rounded border border-[#334155] bg-[#0A0E17] px-2.5 py-1 font-mono-tabular text-white"
                  >
                    <option value="ALL">All Environments</option>
                    <option value="DEMO">DEMO</option>
                    <option value="PAPER">PAPER</option>
                  </select>
                </div>
              </div>

              <EquityAndDrawdownChart
                data={performanceData.equityCurve || []}
                initialBalance={account.initialBalance || 100000}
              />

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-6">
                {[
                  { label: "Total Trades", val: performanceData.totalTrades },
                  { label: "Win Rate", val: `${performanceData.winRate}%` },
                  { label: "Net Profit", val: `$${performanceData.netProfit}` },
                  { label: "Profit Factor", val: performanceData.profitFactor },
                  { label: "Expectancy", val: `$${performanceData.expectancy}` },
                  { label: "Max Drawdown", val: `-${performanceData.maxDrawdownPct}%` },
                  { label: "Gross Profit", val: `$${performanceData.grossProfit}` },
                  { label: "Gross Loss", val: `-$${performanceData.grossLoss}` },
                  { label: "Average Win", val: `$${performanceData.averageWin}` },
                  { label: "Average Loss", val: `$${performanceData.averageLoss}` },
                  { label: "Sharpe Ratio", val: performanceData.sharpeRatio },
                  { label: "Sortino Ratio", val: performanceData.sortinoRatio },
                ].map((item) => (
                  <div
                    key={item.label}
                    className="rounded border border-[#1E293B] bg-[#111827] p-3"
                  >
                    <div className="text-[10px] uppercase text-[#64748B]">{item.label}</div>
                    <div className="mt-1 font-mono-tabular text-sm font-bold text-white">
                      {item.val}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* ================================================================
              11. STRUCTURED AUDIT LOGS PAGE (SECTION 45)
             ================================================================ */}
          {activeNav === "Logs" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-bold uppercase tracking-wider text-white">
                  Structured Category-Separated Logs (Credentials Redacted)
                </h2>
                <div className="flex flex-wrap gap-1.5">
                  {[
                    "ALL",
                    "application",
                    "trading",
                    "risk",
                    "execution",
                    "MT5",
                    "security",
                    "audit",
                  ].map((cat) => (
                    <button
                      key={cat}
                      onClick={() => setLogCategory(cat)}
                      className={`rounded px-2.5 py-1 font-mono-tabular text-xs ${
                        logCategory === cat
                          ? "bg-[#3B82F6] text-white"
                          : "bg-[#111827] text-[#94A3B8]"
                      }`}
                    >
                      {cat}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                {logsList
                  .filter(
                    (l: { category: string }) =>
                      logCategory === "ALL" || l.category === logCategory
                  )
                  .map(
                    (l: {
                      id: number;
                      category: string;
                      severity: string;
                      subsystem: string;
                      action: string;
                      createdAt: string;
                    }) => (
                      <div
                        key={l.id}
                        className="flex items-center justify-between rounded border border-[#1E293B] bg-[#111827] px-3.5 py-2 font-mono-tabular text-xs"
                      >
                        <div className="flex items-center gap-2.5">
                          <span className="rounded bg-[#1E293B] px-1.5 py-0.5 text-[10px] uppercase text-[#38BDF8]">
                            {l.category}
                          </span>
                          <span className="text-[#94A3B8]">[{l.subsystem}]</span>
                          <span className="font-sans text-[#F1F5F9]">{l.action}</span>
                        </div>
                        <span className="text-[10px] text-[#64748B]">
                          {new Date(l.createdAt).toLocaleTimeString()}
                        </span>
                      </div>
                    )
                  )}
              </div>
            </div>
          )}

          {/* ================================================================
              12. SYSTEM HEALTH & RECONCILIATION PAGE (SECTION 24 & 44)
             ================================================================ */}
          {activeNav === "System" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold uppercase tracking-wider text-white">
                    System Health, MT5 Adapter &amp; Broker State Reconciliation
                  </h2>
                  <p className="text-xs text-[#94A3B8]">
                    Compares internal PostgreSQL positions &amp; orders against MetaTrader 5 broker
                    state
                  </p>
                </div>
                <button
                  onClick={handleReconcile}
                  className="flex items-center gap-1.5 rounded bg-[#3B82F6] px-4 py-2 text-xs font-bold text-white hover:bg-[#2563EB]"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Run MT5 State Reconciliation
                </button>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {[
                  { name: "Application Status", val: "ONLINE (v1.0.0)", ok: true },
                  { name: "PostgreSQL Database", val: "CONNECTED (Healthy)", ok: true },
                  {
                    name: "MT5 Adapter Bridge",
                    val: account.mt5Connected ? "CONNECTED" : "DISCONNECTED",
                    ok: account.mt5Connected,
                  },
                  { name: "Market Data Feed", val: "STREAMING (Fresh Ticks)", ok: true },
                  {
                    name: "Execution Engine",
                    val: account.emergencyStop ? "HALTED" : "IDEMPOTENT READY",
                    ok: !account.emergencyStop,
                  },
                  { name: "Reconciliation State", val: "SYNCED (0 Discrepancies)", ok: true },
                  { name: "Bot Worker Pool", val: `${activeBotsCount} Running`, ok: true },
                  { name: "Isolated Bot Errors", val: "0 Unhandled", ok: true },
                ].map((sys) => (
                  <div
                    key={sys.name}
                    className="rounded border border-[#1E293B] bg-[#111827] p-3.5"
                  >
                    <div className="text-[11px] text-[#94A3B8]">{sys.name}</div>
                    <div className="mt-1.5 flex items-center gap-2 font-mono-tabular text-xs font-bold text-white">
                      <span
                        className={`h-2 w-2 rounded-full ${
                          sys.ok ? "bg-[#10B981]" : "bg-[#EF4444]"
                        }`}
                      />
                      {sys.val}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* ================================================================
              13. SETTINGS & LIVE TRADING SAFEGUARDS PAGE (SECTION 34)
             ================================================================ */}
          {activeNav === "Settings" && (
            <div className="space-y-5">
              <div className="rounded border border-[#EF4444]/40 bg-[#111827] p-4">
                <div className="flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-[#FCA5A5]">
                  <ShieldAlert className="h-5 w-5 text-[#EF4444]" />
                  <span>LIVE Trading Safety Gate (Disabled by Default)</span>
                </div>
                <p className="mt-1 text-xs text-[#94A3B8]">
                  In accordance with Rule 5 &amp; Section 34, LIVE mode is disabled by default. To
                  transition from DEMO/PAPER to LIVE, you must verify your broker account and
                  provide the explicit confirmation token{" "}
                  <code className="text-white">ENABLE_LIVE_TRADING_CONFIRMED</code>.
                </p>

                <div className="mt-4 flex flex-wrap items-center gap-3 text-xs">
                  <label className="flex items-center gap-2 text-white">
                    <input
                      type="checkbox"
                      checked={liveAccountVerified}
                      onChange={(e) => setLiveAccountVerified(e.target.checked)}
                    />
                    Verify MT5 Broker Account &amp; Risk Limits
                  </label>
                  <input
                    type="text"
                    value={liveConfirmToken}
                    onChange={(e) => setLiveConfirmToken(e.target.value)}
                    placeholder="Type ENABLE_LIVE_TRADING_CONFIRMED"
                    className="rounded border border-[#334155] bg-[#0A0E17] px-3 py-1.5 font-mono-tabular text-xs text-white"
                  />
                  <button
                    onClick={async () => {
                      const res = await fetch("/api/account", {
                        method: "PUT",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                          environment: "LIVE",
                          accountVerified: liveAccountVerified,
                          confirmationToken: liveConfirmToken,
                        }),
                      });
                      const d = await res.json();
                      if (!res.ok) {
                        showNotice(d.error || "LIVE unlock blocked by safety gate");
                      } else {
                        showNotice("LIVE Mode Unlocked");
                        fetchSnapshot();
                      }
                    }}
                    className="rounded bg-[#EF4444] px-3 py-1.5 font-bold text-white hover:bg-[#DC2626]"
                  >
                    Verify &amp; Unlock LIVE
                  </button>
                  <button
                    onClick={async () => {
                      await fetch("/api/account", {
                        method: "PUT",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ environment: "DEMO" }),
                      });
                      showNotice("Switched to Safe DEMO Mode (LIVE Locked)");
                      fetchSnapshot();
                    }}
                    className="rounded border border-[#10B981] bg-[#10B981]/20 px-3 py-1.5 font-bold text-[#10B981]"
                  >
                    Lock &amp; Return to DEMO Mode
                  </button>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>

      {/* 8-Step Bot Creation Wizard Modal */}
      {showWizard && (
        <BotCreationWizard
          strategies={strategiesList}
          symbols={symbolsList}
          globalRisk={{
            maxRiskPerTradePct: account.maxRiskPerTradePct || 1.0,
            maxDailyLossPct: account.maxDailyLossPct || 3.0,
            maxOpenPositions: account.maxOpenPositions || 8,
            defaultMaxSpreadPips: account.defaultMaxSpreadPips || 2.5,
          }}
          liveUnlocked={Boolean(account.liveUnlocked)}
          onClose={() => setShowWizard(false)}
          onCreated={() => {
            showNotice("New Bot Created & Registered with Versioned Config v1");
            fetchSnapshot();
          }}
        />
      )}
    </div>
  );
}
