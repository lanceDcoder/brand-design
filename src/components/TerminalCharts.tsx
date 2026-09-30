"use client";

import React from "react";

export interface EquityPoint {
  index?: number;
  timestamp?: string;
  equity: number;
  balance?: number;
  drawdownPct?: number;
}

export function EquityAndDrawdownChart({
  data,
  initialBalance = 100000,
  height = 240,
}: {
  data: EquityPoint[];
  initialBalance?: number;
  height?: number;
}) {
  if (!data || data.length === 0) {
    return (
      <div
        style={{ height }}
        className="flex items-center justify-center rounded border border-[#1E293B] bg-[#0A0E17] text-xs text-[#64748B]"
      >
        No equity curve points recorded
      </div>
    );
  }

  const width = 760;
  const topHeight = 155;
  const bottomTop = 175;
  const bottomHeight = 50;

  const equities = data.map((d) => Number(d.equity || initialBalance));
  const minEq = Math.min(...equities, initialBalance * 0.995);
  const maxEq = Math.max(...equities, initialBalance * 1.005);
  const eqRange = Math.max(maxEq - minEq, 1);

  let runningHwm = initialBalance;
  const ddPoints = data.map((d) => {
    const eq = Number(d.equity || initialBalance);
    if (eq > runningHwm) runningHwm = eq;
    if (typeof d.drawdownPct === "number") return d.drawdownPct;
    return runningHwm > 0 ? ((runningHwm - eq) / runningHwm) * 100 : 0;
  });
  const maxDd = Math.max(...ddPoints, 2.0);

  const getX = (i: number) =>
    data.length <= 1 ? width / 2 : (i / (data.length - 1)) * (width - 24) + 12;
  const getEqY = (val: number) =>
    topHeight - 12 - ((val - minEq) / eqRange) * (topHeight - 28);
  const getDdY = (dd: number) =>
    bottomTop + (Math.min(dd, maxDd) / maxDd) * (bottomHeight - 6);

  const linePoints = equities.map((eq, i) => `${getX(i)},${getEqY(eq)}`).join(" ");
  const areaPoints = `${getX(0)},${topHeight - 10} ${linePoints} ${getX(
    equities.length - 1
  )},${topHeight - 10}`;

  const ddLinePoints = ddPoints.map((dd, i) => `${getX(i)},${getDdY(dd)}`).join(" ");
  const ddAreaPoints = `${getX(0)},${bottomTop} ${ddLinePoints} ${getX(
    ddPoints.length - 1
  )},${bottomTop}`;

  const baselineY = getEqY(initialBalance);
  const latestEq = equities[equities.length - 1];
  const isProfitable = latestEq >= initialBalance;

  return (
    <div className="w-full overflow-hidden rounded border border-[#1E293B] bg-[#0A0E17] p-3">
      <div className="mb-2 flex items-center justify-between text-xs">
        <div className="flex items-center gap-4">
          <span className="font-semibold uppercase tracking-wider text-[#94A3B8]">
            Equity Curve &amp; Drawdown Underwater
          </span>
          <span className="flex items-center gap-1.5 text-[11px] text-[#64748B]">
            <span className="inline-block h-2 w-2 rounded-full bg-[#10B981]" /> Equity ($)
          </span>
          <span className="flex items-center gap-1.5 text-[11px] text-[#64748B]">
            <span className="inline-block h-2 w-2 rounded-full bg-[#EF4444]" /> Drawdown (%)
          </span>
        </div>
        <div className="font-mono-tabular flex items-center gap-4 text-xs">
          <span className="text-[#94A3B8]">
            Start:{" "}
            <strong className="text-[#F1F5F9]">
              ${initialBalance.toLocaleString("en-US", { minimumFractionDigits: 2 })}
            </strong>
          </span>
          <span className="text-[#94A3B8]">
            Latest:{" "}
            <strong className={isProfitable ? "text-[#10B981]" : "text-[#EF4444]"}>
              ${latestEq.toLocaleString("en-US", { minimumFractionDigits: 2 })}
            </strong>
          </span>
          <span className="text-[#94A3B8]">
            Peak DD:{" "}
            <strong className="text-[#F59E0B]">
              -{Math.max(...ddPoints, 0).toFixed(2)}%
            </strong>
          </span>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} 232`}
        className="w-full select-none"
        style={{ height }}
        preserveAspectRatio="none"
      >
        <defs>
          <linearGradient id="eqGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={isProfitable ? "#10B981" : "#3B82F6"} stopOpacity="0.28" />
            <stop offset="100%" stopColor={isProfitable ? "#10B981" : "#3B82F6"} stopOpacity="0.0" />
          </linearGradient>
          <linearGradient id="ddGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#EF4444" stopOpacity="0.06" />
            <stop offset="100%" stopColor="#EF4444" stopOpacity="0.32" />
          </linearGradient>
        </defs>

        {/* Grid lines */}
        {[0.2, 0.5, 0.8].map((pct, idx) => (
          <line
            key={idx}
            x1={12}
            x2={width - 12}
            y1={topHeight * pct}
            y2={topHeight * pct}
            stroke="#1E293B"
            strokeDasharray="3 3"
            strokeWidth="1"
          />
        ))}

        {/* Initial Balance Baseline */}
        <line
          x1={12}
          x2={width - 12}
          y1={baselineY}
          y2={baselineY}
          stroke="#475569"
          strokeDasharray="4 4"
          strokeWidth="1"
        />

        {/* Equity Area & Line */}
        <polygon points={areaPoints} fill="url(#eqGrad)" />
        <polyline
          fill="none"
          stroke={isProfitable ? "#10B981" : "#3B82F6"}
          strokeWidth="2"
          points={linePoints}
        />

        {/* Divider */}
        <line
          x1={12}
          x2={width - 12}
          y1={bottomTop}
          y2={bottomTop}
          stroke="#1E293B"
          strokeWidth="1"
        />

        {/* Underwater Drawdown Area & Line */}
        <polygon points={ddAreaPoints} fill="url(#ddGrad)" />
        <polyline fill="none" stroke="#EF4444" strokeWidth="1.5" points={ddLinePoints} />
      </svg>
    </div>
  );
}

export interface OhlcCandle {
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export function OhlcCandlestickChart({
  candles,
  symbol,
  brokerSymbol,
  timeframe,
  digits = 5,
}: {
  candles: OhlcCandle[];
  symbol: string;
  brokerSymbol: string;
  timeframe: string;
  digits?: number;
}) {
  const slice = candles.slice(-48);
  if (slice.length === 0) {
    return null;
  }

  const width = 760;
  const height = 250;
  const padX = 16;
  const padY = 18;

  const highs = slice.map((c) => c.high);
  const lows = slice.map((c) => c.low);
  const minPrice = Math.min(...lows);
  const maxPrice = Math.max(...highs);
  const range = Math.max(maxPrice - minPrice, 0.0001);

  const getY = (p: number) =>
    height - padY - ((p - minPrice) / range) * (height - padY * 2);

  const stepX = (width - padX * 2) / slice.length;
  const candleWidth = Math.max(4, stepX * 0.62);

  // Compute fast EMA(9) and slow EMA(21) overlay
  const ema9: number[] = [];
  const ema21: number[] = [];
  slice.forEach((c, idx) => {
    if (idx === 0) {
      ema9.push(c.close);
      ema21.push(c.close);
    } else {
      ema9.push(c.close * (2 / 10) + ema9[idx - 1] * (8 / 10));
      ema21.push(c.close * (2 / 22) + ema21[idx - 1] * (20 / 22));
    }
  });

  const ema9Points = ema9
    .map((val, idx) => `${padX + idx * stepX + stepX / 2},${getY(val)}`)
    .join(" ");
  const ema21Points = ema21
    .map((val, idx) => `${padX + idx * stepX + stepX / 2},${getY(val)}`)
    .join(" ");

  const lastBar = slice[slice.length - 1];

  return (
    <div className="w-full rounded border border-[#1E293B] bg-[#0A0E17] p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-3">
          <span className="font-mono-tabular text-sm font-bold text-[#F1F5F9]">
            {symbol}
          </span>
          <span className="rounded bg-[#1E293B] px-1.5 py-0.5 font-mono-tabular text-[11px] text-[#38BDF8]">
            Broker: {brokerSymbol}
          </span>
          <span className="rounded bg-[#1E293B] px-1.5 py-0.5 font-mono-tabular text-[11px] text-[#94A3B8]">
            {timeframe}
          </span>
          <span className="flex items-center gap-1 text-[11px] text-[#38BDF8]">
            <span className="inline-block h-2 w-2 rounded-full bg-[#38BDF8]" /> EMA(9)
          </span>
          <span className="flex items-center gap-1 text-[11px] text-[#F59E0B]">
            <span className="inline-block h-2 w-2 rounded-full bg-[#F59E0B]" /> EMA(21)
          </span>
        </div>
        <div className="font-mono-tabular flex items-center gap-3 text-[11px] text-[#94A3B8]">
          <span>O: {lastBar.open.toFixed(digits)}</span>
          <span>H: {lastBar.high.toFixed(digits)}</span>
          <span>L: {lastBar.low.toFixed(digits)}</span>
          <span className="font-semibold text-[#F1F5F9]">
            C: {lastBar.close.toFixed(digits)}
          </span>
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="h-60 w-full select-none">
        {[0.2, 0.4, 0.6, 0.8].map((pct, i) => {
          const y = height * pct;
          const priceLabel = (maxPrice - pct * range).toFixed(digits);
          return (
            <g key={i}>
              <line
                x1={padX}
                x2={width - 65}
                y1={y}
                y2={y}
                stroke="#1E293B"
                strokeDasharray="3 3"
              />
              <text
                x={width - 60}
                y={y + 3}
                fill="#64748B"
                fontSize="10"
                fontFamily="monospace"
              >
                {priceLabel}
              </text>
            </g>
          );
        })}

        {slice.map((bar, idx) => {
          const xCenter = padX + idx * stepX + stepX / 2;
          const isBull = bar.close >= bar.open;
          const color = isBull ? "#10B981" : "#EF4444";
          const yHigh = getY(bar.high);
          const yLow = getY(bar.low);
          const yOpen = getY(bar.open);
          const yClose = getY(bar.close);
          const bodyTop = Math.min(yOpen, yClose);
          const bodyHeight = Math.max(2, Math.abs(yClose - yOpen));

          return (
            <g key={bar.timestamp + idx}>
              <line
                x1={xCenter}
                x2={xCenter}
                y1={yHigh}
                y2={yLow}
                stroke={color}
                strokeWidth="1.2"
              />
              <rect
                x={xCenter - candleWidth / 2}
                y={bodyTop}
                width={candleWidth}
                height={bodyHeight}
                fill={color}
                rx="0.5"
              />
            </g>
          );
        })}

        <polyline fill="none" stroke="#38BDF8" strokeWidth="1.5" points={ema9Points} />
        <polyline fill="none" stroke="#F59E0B" strokeWidth="1.5" points={ema21Points} />
      </svg>
    </div>
  );
}
