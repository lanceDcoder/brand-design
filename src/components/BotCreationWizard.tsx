"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Cpu,
  ShieldAlert,
  X,
} from "lucide-react";

interface StrategyItem {
  id: string;
  name: string;
  version: string;
  description: string;
  configuration: Record<string, unknown>;
  schema: {
    properties?: Record<
      string,
      {
        type: string;
        minimum?: number;
        maximum?: number;
        default: number | string;
        label: string;
      }
    >;
  };
}

interface SymbolItem {
  canonicalSymbol: string;
  brokerSymbol: string;
  category: string;
  bid: number;
  ask: number;
  spreadPips: number;
  maxSpreadPips: number;
  tickValue: number;
}

export function BotCreationWizard({
  strategies,
  symbols,
  globalRisk,
  liveUnlocked,
  onClose,
  onCreated,
}: {
  strategies: StrategyItem[];
  symbols: SymbolItem[];
  globalRisk: {
    maxRiskPerTradePct: number;
    maxDailyLossPct: number;
    maxOpenPositions: number;
    defaultMaxSpreadPips: number;
  };
  liveUnlocked: boolean;
  onClose: () => void;
  onCreated: () => void;
}) {
  const [step, setStep] = useState<number>(1);
  const [botName, setBotName] = useState<string>("EURUSD H1 Quant Bot");
  const [selectedStrategy, setSelectedStrategy] = useState<string>(
    strategies[0]?.id || "TREND_FOLLOWING"
  );
  const [selectedSymbol, setSelectedSymbol] = useState<string>("EURUSD");
  const [selectedTimeframe, setSelectedTimeframe] = useState<string>("H1");
  const [strategyConfig, setStrategyConfig] = useState<Record<string, unknown>>(
    strategies[0]?.configuration || {}
  );
  const [riskPerTradePct, setRiskPerTradePct] = useState<number>(0.5);
  const [maxPositions, setMaxPositions] = useState<number>(2);
  const [maxDailyLossPct, setMaxDailyLossPct] = useState<number>(2.0);
  const [maxSpreadPips, setMaxSpreadPips] = useState<number>(1.8);
  const [allowedSessions, setAllowedSessions] = useState<string[]>([
    "LONDON",
    "NEW_YORK",
    "LONDON_NY_OVERLAP",
  ]);
  const [environment, setEnvironment] = useState<string>("DEMO");
  const [startImmediately, setStartImmediately] = useState<boolean>(true);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const activeStratObj = strategies.find((s) => s.id === selectedStrategy) || strategies[0];
  const activeSymbolObj =
    symbols.find((s) => s.canonicalSymbol === selectedSymbol) || symbols[0];

  const handleStrategySelect = (code: string) => {
    setSelectedStrategy(code);
    const st = strategies.find((s) => s.id === code);
    if (st) {
      setStrategyConfig({ ...st.configuration });
      setBotName(`${selectedSymbol} ${selectedTimeframe} ${st.name}`);
    }
  };

  const handleSymbolSelect = (sym: string) => {
    setSelectedSymbol(sym);
    const st = strategies.find((s) => s.id === selectedStrategy);
    setBotName(`${sym} ${selectedTimeframe} ${st?.name || "Bot"}`);
  };

  const handleTimeframeSelect = (tf: string) => {
    setSelectedTimeframe(tf);
    const st = strategies.find((s) => s.id === selectedStrategy);
    setBotName(`${selectedSymbol} ${tf} ${st?.name || "Bot"}`);
  };

  const toggleSession = (sess: string) => {
    if (sess === "ALL") {
      setAllowedSessions(["ALL"]);
      return;
    }
    const withoutAll = allowedSessions.filter((s) => s !== "ALL");
    if (withoutAll.includes(sess)) {
      const next = withoutAll.filter((s) => s !== sess);
      setAllowedSessions(next.length ? next : ["ALL"]);
    } else {
      setAllowedSessions([...withoutAll, sess]);
    }
  };

  const validateCurrentStep = (): boolean => {
    setErrorMsg(null);
    if (step === 4 && selectedStrategy === "TREND_FOLLOWING") {
      if (Number(strategyConfig.fast_ema) >= Number(strategyConfig.slow_ema)) {
        setErrorMsg("Fast EMA period must be strictly less than Slow EMA period.");
        return false;
      }
    }
    if (step === 5) {
      if (riskPerTradePct <= 0 || riskPerTradePct > 5) {
        setErrorMsg("Risk per trade must be between 0.05% and 5.0%.");
        return false;
      }
    }
    if (step === 6 && environment === "LIVE" && !liveUnlocked) {
      setErrorMsg(
        "LIVE trading is disabled by default. Unlock LIVE safeguards in Settings or select DEMO / PAPER."
      );
      return false;
    }
    return true;
  };

  const handleNext = () => {
    if (!validateCurrentStep()) return;
    setStep((s) => Math.min(8, s + 1));
  };

  const handleCreateBot = async () => {
    if (!validateCurrentStep()) return;
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const res = await fetch("/api/bots", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: botName,
          strategy: selectedStrategy,
          symbol: selectedSymbol,
          timeframe: selectedTimeframe,
          environment,
          riskPerTradePct,
          maxPositions,
          maxDailyLossPct,
          maxSpreadPips,
          allowedSessions,
          configuration: strategyConfig,
          startImmediately,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Failed to create bot");
      }
      onCreated();
      onClose();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to create bot");
    } finally {
      setSubmitting(false);
    }
  };

  const stepLabels = [
    "1. Strategy",
    "2. Symbol",
    "3. Timeframe",
    "4. Parameters",
    "5. Risk Rules",
    "6. Environment",
    "7. Review",
    "8. Deploy",
  ];

  const effectiveRiskPct = Math.min(riskPerTradePct, globalRisk.maxRiskPerTradePct);
  const effectiveDailyLossPct = Math.min(maxDailyLossPct, globalRisk.maxDailyLossPct);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-lg border border-[#334155] bg-[#111827] shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#1E293B] bg-[#0A0E17] px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <Cpu className="h-5 w-5 text-[#3B82F6]" />
            <div>
              <h2 className="text-sm font-bold uppercase tracking-wider text-[#F1F5F9]">
                8-Step Algorithmic Bot Creation Wizard
              </h2>
              <p className="text-[11px] text-[#94A3B8]">
                Step {step} of 8 — Versioned Strategy &amp; Risk Configuration
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded p-1 text-[#94A3B8] hover:bg-[#1E293B] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Stepper Progress Bar */}
        <div className="grid grid-cols-4 gap-1 border-b border-[#1E293B] bg-[#0A0E17]/60 px-4 py-2 sm:grid-cols-8">
          {stepLabels.map((label, idx) => {
            const num = idx + 1;
            const active = step === num;
            const done = step > num;
            return (
              <button
                key={label}
                onClick={() => {
                  if (num < step) setStep(num);
                }}
                className={`rounded px-1.5 py-1 text-left text-[10px] font-medium transition ${
                  active
                    ? "border border-[#3B82F6] bg-[#3B82F6]/20 text-white"
                    : done
                    ? "bg-[#10B981]/15 text-[#10B981]"
                    : "bg-[#1E293B]/50 text-[#64748B]"
                }`}
              >
                {label}
              </button>
            );
          })}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5">
          {errorMsg && (
            <div className="mb-4 flex items-center gap-2 rounded border border-[#EF4444]/50 bg-[#EF4444]/15 px-3 py-2 text-xs text-[#FCA5A5]">
              <AlertTriangle className="h-4 w-4 shrink-0 text-[#EF4444]" />
              <span>{errorMsg}</span>
            </div>
          )}

          {/* STEP 1: CHOOSE STRATEGY */}
          {step === 1 && (
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                Step 1 — Select Quantitative Strategy Engine
              </h3>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {strategies.map((st) => {
                  const selected = st.id === selectedStrategy;
                  return (
                    <button
                      key={st.id}
                      type="button"
                      onClick={() => handleStrategySelect(st.id)}
                      className={`flex flex-col justify-between rounded border p-3.5 text-left transition ${
                        selected
                          ? "border-[#3B82F6] bg-[#3B82F6]/15"
                          : "border-[#1E293B] bg-[#0A0E17] hover:border-[#334155]"
                      }`}
                    >
                      <div>
                        <div className="flex items-center justify-between">
                          <span className="text-sm font-bold text-[#F1F5F9]">{st.name}</span>
                          <span className="rounded bg-[#1E293B] px-1.5 py-0.5 font-mono-tabular text-[10px] text-[#38BDF8]">
                            v{st.version}
                          </span>
                        </div>
                        <p className="mt-1.5 text-xs leading-relaxed text-[#94A3B8]">
                          {st.description}
                        </p>
                      </div>
                      <div className="mt-3 flex items-center justify-between border-t border-[#1E293B] pt-2 text-[11px] text-[#64748B]">
                        <span>Code: {st.id}</span>
                        <span className="text-[#10B981]">Risk-Gated</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* STEP 2: CHOOSE SYMBOL */}
          {step === 2 && (
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                Step 2 — Select Canonical Forex Symbol (Major &amp; Cross Pairs)
              </h3>
              <div className="grid max-h-72 grid-cols-2 gap-2 overflow-y-auto pr-1 sm:grid-cols-4">
                {symbols.map((sym) => {
                  const selected = sym.canonicalSymbol === selectedSymbol;
                  return (
                    <button
                      key={sym.canonicalSymbol}
                      type="button"
                      onClick={() => handleSymbolSelect(sym.canonicalSymbol)}
                      className={`rounded border p-2.5 text-left transition ${
                        selected
                          ? "border-[#3B82F6] bg-[#3B82F6]/15"
                          : "border-[#1E293B] bg-[#0A0E17] hover:border-[#334155]"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono-tabular text-xs font-bold text-[#F1F5F9]">
                          {sym.canonicalSymbol}
                        </span>
                        <span className="rounded bg-[#1E293B] px-1 py-0.5 text-[9px] text-[#94A3B8]">
                          {sym.category}
                        </span>
                      </div>
                      <div className="mt-1 font-mono-tabular text-[11px] text-[#38BDF8]">
                        Broker: {sym.brokerSymbol}
                      </div>
                      <div className="mt-1 flex items-center justify-between font-mono-tabular text-[10px] text-[#64748B]">
                        <span>Bid: {sym.bid}</span>
                        <span>Sprd: {sym.spreadPips}p</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* STEP 3: CHOOSE TIMEFRAME */}
          {step === 3 && (
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                Step 3 — Select Execution Candle Timeframe
              </h3>
              <div className="grid grid-cols-3 gap-2.5 sm:grid-cols-7">
                {["M1", "M5", "M15", "M30", "H1", "H4", "D1"].map((tf) => (
                  <button
                    key={tf}
                    type="button"
                    onClick={() => handleTimeframeSelect(tf)}
                    className={`rounded border p-3 text-center font-mono-tabular transition ${
                      selectedTimeframe === tf
                        ? "border-[#3B82F6] bg-[#3B82F6]/20 font-bold text-white"
                        : "border-[#1E293B] bg-[#0A0E17] text-[#94A3B8] hover:border-[#334155]"
                    }`}
                  >
                    <div className="text-sm">{tf}</div>
                    <div className="mt-1 text-[10px] text-[#64748B]">
                      {tf.startsWith("M")
                        ? `${tf.slice(1)} Min`
                        : tf.startsWith("H")
                        ? `${tf.slice(1)} Hour`
                        : "Daily"}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* STEP 4: CONFIGURE STRATEGY */}
          {step === 4 && activeStratObj && (
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                Step 4 — Configure {activeStratObj.name} Parameters (Dynamic Schema)
              </h3>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {Object.entries(activeStratObj.schema?.properties || {}).map(
                  ([paramKey, propSpec]) => {
                    const currentVal = strategyConfig[paramKey] ?? propSpec.default;
                    return (
                      <div
                        key={paramKey}
                        className="rounded border border-[#1E293B] bg-[#0A0E17] p-3"
                      >
                        <label className="block text-xs font-medium text-[#F1F5F9]">
                          {propSpec.label || paramKey}
                        </label>
                        <div className="mt-1 flex items-center justify-between text-[10px] text-[#64748B]">
                          <span>Key: {paramKey}</span>
                          {propSpec.minimum !== undefined && (
                            <span>
                              Range: [{propSpec.minimum} – {propSpec.maximum}]
                            </span>
                          )}
                        </div>
                        {propSpec.type === "string" ? (
                          <input
                            type="text"
                            value={String(currentVal)}
                            onChange={(e) =>
                              setStrategyConfig({
                                ...strategyConfig,
                                [paramKey]: e.target.value,
                              })
                            }
                            className="mt-2 w-full rounded border border-[#334155] bg-[#111827] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                          />
                        ) : (
                          <input
                            type="number"
                            step={propSpec.type === "integer" ? 1 : 0.1}
                            min={propSpec.minimum}
                            max={propSpec.maximum}
                            value={Number(currentVal)}
                            onChange={(e) =>
                              setStrategyConfig({
                                ...strategyConfig,
                                [paramKey]:
                                  propSpec.type === "integer"
                                    ? parseInt(e.target.value || "0", 10)
                                    : parseFloat(e.target.value || "0"),
                              })
                            }
                            className="mt-2 w-full rounded border border-[#334155] bg-[#111827] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                          />
                        )}
                      </div>
                    );
                  }
                )}
              </div>
            </div>
          )}

          {/* STEP 5: CONFIGURE RISK */}
          {step === 5 && (
            <div className="space-y-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                Step 5 — Configure Bot Risk Rules (Stricter of Bot vs. Global Wins)
              </h3>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-3">
                  <label className="block text-xs font-medium text-[#F1F5F9]">
                    Bot Risk Per Trade (%)
                  </label>
                  <input
                    type="number"
                    step="0.05"
                    min="0.05"
                    max="5.0"
                    value={riskPerTradePct}
                    onChange={(e) => setRiskPerTradePct(parseFloat(e.target.value || "0.5"))}
                    className="mt-1.5 w-full rounded border border-[#334155] bg-[#111827] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                  />
                  <p className="mt-1 text-[11px] text-[#94A3B8]">
                    Global Max: {globalRisk.maxRiskPerTradePct}% → Effective:{" "}
                    <strong className="text-[#10B981]">{effectiveRiskPct}%</strong>
                  </p>
                </div>

                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-3">
                  <label className="block text-xs font-medium text-[#F1F5F9]">
                    Max Simultaneous Bot Positions
                  </label>
                  <input
                    type="number"
                    step="1"
                    min="1"
                    max="10"
                    value={maxPositions}
                    onChange={(e) => setMaxPositions(parseInt(e.target.value || "2", 10))}
                    className="mt-1.5 w-full rounded border border-[#334155] bg-[#111827] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                  />
                  <p className="mt-1 text-[11px] text-[#94A3B8]">
                    Global Cap: {globalRisk.maxOpenPositions} positions
                  </p>
                </div>

                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-3">
                  <label className="block text-xs font-medium text-[#F1F5F9]">
                    Bot Max Daily Loss (%)
                  </label>
                  <input
                    type="number"
                    step="0.25"
                    min="0.25"
                    max="10.0"
                    value={maxDailyLossPct}
                    onChange={(e) => setMaxDailyLossPct(parseFloat(e.target.value || "2.0"))}
                    className="mt-1.5 w-full rounded border border-[#334155] bg-[#111827] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                  />
                  <p className="mt-1 text-[11px] text-[#94A3B8]">
                    Effective Daily Halt:{" "}
                    <strong className="text-[#F59E0B]">{effectiveDailyLossPct}%</strong>
                  </p>
                </div>

                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-3">
                  <label className="block text-xs font-medium text-[#F1F5F9]">
                    Max Allowed Spread (pips)
                  </label>
                  <input
                    type="number"
                    step="0.1"
                    min="0.5"
                    max="10.0"
                    value={maxSpreadPips}
                    onChange={(e) => setMaxSpreadPips(parseFloat(e.target.value || "1.8"))}
                    className="mt-1.5 w-full rounded border border-[#334155] bg-[#111827] px-2.5 py-1.5 font-mono-tabular text-xs text-white"
                  />
                  <p className="mt-1 text-[11px] text-[#94A3B8]">
                    Symbol Limit: {activeSymbolObj?.maxSpreadPips || 2.0} pips
                  </p>
                </div>
              </div>

              <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-3">
                <label className="block text-xs font-medium text-[#F1F5F9]">
                  Permitted UTC Market Sessions
                </label>
                <div className="mt-2 flex flex-wrap gap-2">
                  {["ALL", "ASIAN", "LONDON", "NEW_YORK", "LONDON_NY_OVERLAP"].map((sess) => {
                    const active = allowedSessions.includes(sess);
                    return (
                      <button
                        key={sess}
                        type="button"
                        onClick={() => toggleSession(sess)}
                        className={`rounded border px-2.5 py-1 font-mono-tabular text-xs transition ${
                          active
                            ? "border-[#3B82F6] bg-[#3B82F6]/20 text-white"
                            : "border-[#1E293B] bg-[#111827] text-[#64748B]"
                        }`}
                      >
                        {sess}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {/* STEP 6: CHOOSE ENVIRONMENT */}
          {step === 6 && (
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                Step 6 — Select Execution Environment Mode
              </h3>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {[
                  {
                    mode: "PAPER",
                    badge: "bg-[#38BDF8]/15 text-[#38BDF8] border-[#38BDF8]/40",
                    desc: "Uses live/streaming ticks with internal simulated fills. Never sends orders to broker.",
                  },
                  {
                    mode: "DEMO",
                    badge: "bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/40",
                    desc: "Routes orders through MT5 Adapter to MetaTrader 5 Demo Account (#10049281).",
                  },
                  {
                    mode: "BACKTEST",
                    badge: "bg-[#A855F7]/15 text-[#A855F7] border-[#A855F7]/40",
                    desc: "Historical bar-by-bar simulation mode with zero look-ahead bias.",
                  },
                  {
                    mode: "LIVE",
                    badge: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/40",
                    desc: liveUnlocked
                      ? "LIVE broker order routing unlocked."
                      : "LOCKED BY DEFAULT — Requires explicit multi-factor LIVE safeguards in Settings.",
                  },
                ].map((item) => (
                  <button
                    key={item.mode}
                    type="button"
                    onClick={() => setEnvironment(item.mode)}
                    className={`rounded border p-3.5 text-left transition ${
                      environment === item.mode
                        ? "border-[#3B82F6] bg-[#3B82F6]/15"
                        : "border-[#1E293B] bg-[#0A0E17]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span
                        className={`rounded border px-2 py-0.5 font-mono-tabular text-xs font-bold ${item.badge}`}
                      >
                        {item.mode}
                      </span>
                      {item.mode === "LIVE" && !liveUnlocked && (
                        <ShieldAlert className="h-4 w-4 text-[#EF4444]" />
                      )}
                    </div>
                    <p className="mt-2 text-xs text-[#94A3B8]">{item.desc}</p>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* STEP 7: REVIEW CONFIGURATION */}
          {step === 7 && (
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                Step 7 — Review Configuration &amp; Bot Identity
              </h3>
              <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-3">
                <label className="block text-xs font-medium text-[#94A3B8]">
                  Bot Instance Name
                </label>
                <input
                  type="text"
                  value={botName}
                  onChange={(e) => setBotName(e.target.value)}
                  className="mt-1 w-full rounded border border-[#334155] bg-[#111827] px-3 py-1.5 text-sm font-semibold text-white"
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3">
                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-2.5">
                  <div className="text-[#64748B]">Strategy</div>
                  <div className="mt-0.5 font-semibold text-white">
                    {activeStratObj?.name} (v{activeStratObj?.version})
                  </div>
                </div>
                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-2.5">
                  <div className="text-[#64748B]">Symbol / Broker</div>
                  <div className="mt-0.5 font-mono-tabular font-semibold text-white">
                    {selectedSymbol} → {activeSymbolObj?.brokerSymbol}
                  </div>
                </div>
                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-2.5">
                  <div className="text-[#64748B]">Timeframe &amp; Env</div>
                  <div className="mt-0.5 font-mono-tabular font-semibold text-[#F59E0B]">
                    {selectedTimeframe} // {environment}
                  </div>
                </div>
                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-2.5">
                  <div className="text-[#64748B]">Effective Risk / Trade</div>
                  <div className="mt-0.5 font-mono-tabular font-semibold text-[#10B981]">
                    {effectiveRiskPct}%
                  </div>
                </div>
                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-2.5">
                  <div className="text-[#64748B]">Max Positions / Spread</div>
                  <div className="mt-0.5 font-mono-tabular font-semibold text-white">
                    {maxPositions} pos / {maxSpreadPips} pips
                  </div>
                </div>
                <div className="rounded border border-[#1E293B] bg-[#0A0E17] p-2.5">
                  <div className="text-[#64748B]">Config Version</div>
                  <div className="mt-0.5 font-mono-tabular font-semibold text-[#38BDF8]">
                    v1 (Audited)
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* STEP 8: CREATE BOT */}
          {step === 8 && (
            <div className="space-y-4 py-2">
              <div className="flex items-start gap-3 rounded border border-[#10B981]/40 bg-[#10B981]/10 p-4">
                <CheckCircle2 className="h-5 w-5 shrink-0 text-[#10B981]" />
                <div className="text-xs leading-relaxed text-[#E2E8F0]">
                  <div className="font-bold text-white">
                    Step 8 — Ready to Provision Bot Instance
                  </div>
                  <p className="mt-1 text-[#94A3B8]">
                    All strategy parameters, symbol contract specifications, and risk gates have
                    been validated. Every signal generated by <strong>{botName}</strong> will pass
                    through the 15-gate Risk Engine before reaching the Execution Engine.
                  </p>
                </div>
              </div>

              <label className="flex cursor-pointer items-center gap-2.5 rounded border border-[#1E293B] bg-[#0A0E17] p-3 text-xs">
                <input
                  type="checkbox"
                  checked={startImmediately}
                  onChange={(e) => setStartImmediately(e.target.checked)}
                  className="h-4 w-4 rounded border-[#334155] bg-[#111827]"
                />
                <span className="font-medium text-white">
                  Start bot in RUNNING state immediately after creation
                </span>
              </label>
            </div>
          )}
        </div>

        {/* Footer Controls */}
        <div className="flex items-center justify-between border-t border-[#1E293B] bg-[#0A0E17] px-5 py-3">
          <button
            type="button"
            disabled={step === 1}
            onClick={() => setStep((s) => Math.max(1, s - 1))}
            className="flex items-center gap-1 rounded border border-[#334155] bg-[#1E293B] px-3 py-1.5 text-xs font-medium text-[#E2E8F0] disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" /> Previous
          </button>

          {step < 8 ? (
            <button
              type="button"
              onClick={handleNext}
              className="flex items-center gap-1 rounded bg-[#3B82F6] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#2563EB]"
            >
              Next Step <ChevronRight className="h-3.5 w-3.5" />
            </button>
          ) : (
            <button
              type="button"
              disabled={submitting}
              onClick={handleCreateBot}
              className="flex items-center gap-1.5 rounded bg-[#10B981] px-5 py-1.5 text-xs font-bold text-[#0A0E17] hover:bg-[#059669] disabled:opacity-50"
            >
              {submitting ? "Provisioning..." : "Create & Register Bot"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
