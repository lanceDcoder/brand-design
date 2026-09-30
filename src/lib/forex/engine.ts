export interface ForexSymbolSpec {
  canonicalSymbol: string;
  brokerSymbol: string;
  baseCurrency: string;
  quoteCurrency: string;
  category: "MAJOR" | "CROSS" | "CUSTOM";
  digits: number;
  point: number;
  pipSize: number;
  tickSize: number;
  tickValue: number;
  contractSize: number;
  minVolume: number;
  maxVolume: number;
  volumeStep: number;
  maxSpreadPips: number;
  bid: number;
  ask: number;
  spreadPips: number;
  dailyChangePct: number;
}

export const INITIAL_FOREX_SYMBOLS: ForexSymbolSpec[] = [
  // 7 Major Pairs
  { canonicalSymbol: "EURUSD", brokerSymbol: "EURUSDm", baseCurrency: "EUR", quoteCurrency: "USD", category: "MAJOR", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 1.0, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 1.6, bid: 1.08452, ask: 1.08463, spreadPips: 1.1, dailyChangePct: 0.28 },
  { canonicalSymbol: "GBPUSD", brokerSymbol: "GBPUSDm", baseCurrency: "GBP", quoteCurrency: "USD", category: "MAJOR", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 1.0, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 1.8, bid: 1.26834, ask: 1.26847, spreadPips: 1.3, dailyChangePct: 0.41 },
  { canonicalSymbol: "USDJPY", brokerSymbol: "USDJPYm", baseCurrency: "USD", quoteCurrency: "JPY", category: "MAJOR", digits: 3, point: 0.001, pipSize: 0.01, tickSize: 0.001, tickValue: 0.66, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 1.6, bid: 151.425, ask: 151.437, spreadPips: 1.2, dailyChangePct: -0.19 },
  { canonicalSymbol: "USDCHF", brokerSymbol: "USDCHFm", baseCurrency: "USD", quoteCurrency: "CHF", category: "MAJOR", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 1.12, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 1.9, bid: 0.88940, ask: 0.88954, spreadPips: 1.4, dailyChangePct: -0.11 },
  { canonicalSymbol: "AUDUSD", brokerSymbol: "AUDUSDm", baseCurrency: "AUD", quoteCurrency: "USD", category: "MAJOR", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 1.0, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 1.8, bid: 0.65382, ask: 0.65395, spreadPips: 1.3, dailyChangePct: 0.34 },
  { canonicalSymbol: "USDCAD", brokerSymbol: "USDCADm", baseCurrency: "USD", quoteCurrency: "CAD", category: "MAJOR", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 0.74, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 1.9, bid: 1.35780, ask: 1.35795, spreadPips: 1.5, dailyChangePct: 0.08 },
  { canonicalSymbol: "NZDUSD", brokerSymbol: "NZDUSDm", baseCurrency: "NZD", quoteCurrency: "USD", category: "MAJOR", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 1.0, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.0, bid: 0.60125, ask: 0.60140, spreadPips: 1.5, dailyChangePct: 0.22 },
  // 13 Cross Pairs
  { canonicalSymbol: "EURGBP", brokerSymbol: "EURGBPm", baseCurrency: "EUR", quoteCurrency: "GBP", category: "CROSS", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 1.27, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.0, bid: 0.85512, ask: 0.85527, spreadPips: 1.5, dailyChangePct: -0.14 },
  { canonicalSymbol: "EURJPY", brokerSymbol: "EURJPYm", baseCurrency: "EUR", quoteCurrency: "JPY", category: "CROSS", digits: 3, point: 0.001, pipSize: 0.01, tickSize: 0.001, tickValue: 0.66, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.2, bid: 164.215, ask: 164.233, spreadPips: 1.8, dailyChangePct: 0.15 },
  { canonicalSymbol: "EURCHF", brokerSymbol: "EURCHFm", baseCurrency: "EUR", quoteCurrency: "CHF", category: "CROSS", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 1.12, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.2, bid: 0.96450, ask: 0.96467, spreadPips: 1.7, dailyChangePct: 0.09 },
  { canonicalSymbol: "GBPJPY", brokerSymbol: "GBPJPYm", baseCurrency: "GBP", quoteCurrency: "JPY", category: "CROSS", digits: 3, point: 0.001, pipSize: 0.01, tickSize: 0.001, tickValue: 0.66, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.8, bid: 192.030, ask: 192.052, spreadPips: 2.2, dailyChangePct: 0.52 },
  { canonicalSymbol: "GBPCHF", brokerSymbol: "GBPCHFm", baseCurrency: "GBP", quoteCurrency: "CHF", category: "CROSS", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 1.12, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.8, bid: 1.12790, ask: 1.12811, spreadPips: 2.1, dailyChangePct: 0.29 },
  { canonicalSymbol: "AUDJPY", brokerSymbol: "AUDJPYm", baseCurrency: "AUD", quoteCurrency: "JPY", category: "CROSS", digits: 3, point: 0.001, pipSize: 0.01, tickSize: 0.001, tickValue: 0.66, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.4, bid: 99.005, ask: 99.023, spreadPips: 1.8, dailyChangePct: 0.18 },
  { canonicalSymbol: "CADJPY", brokerSymbol: "CADJPYm", baseCurrency: "CAD", quoteCurrency: "JPY", category: "CROSS", digits: 3, point: 0.001, pipSize: 0.01, tickSize: 0.001, tickValue: 0.66, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.5, bid: 111.520, ask: 111.539, spreadPips: 1.9, dailyChangePct: -0.24 },
  { canonicalSymbol: "CHFJPY", brokerSymbol: "CHFJPYm", baseCurrency: "CHF", quoteCurrency: "JPY", category: "CROSS", digits: 3, point: 0.001, pipSize: 0.01, tickSize: 0.001, tickValue: 0.66, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.6, bid: 170.250, ask: 170.270, spreadPips: 2.0, dailyChangePct: 0.11 },
  { canonicalSymbol: "EURNZD", brokerSymbol: "EURNZDm", baseCurrency: "EUR", quoteCurrency: "NZD", category: "CROSS", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 0.60, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 3.2, bid: 1.80390, ask: 1.80414, spreadPips: 2.4, dailyChangePct: 0.06 },
  { canonicalSymbol: "GBPAUD", brokerSymbol: "GBPAUDm", baseCurrency: "GBP", quoteCurrency: "AUD", category: "CROSS", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 0.65, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 3.0, bid: 1.93970, ask: 1.93993, spreadPips: 2.3, dailyChangePct: 0.07 },
  { canonicalSymbol: "GBPCAD", brokerSymbol: "GBPCADm", baseCurrency: "GBP", quoteCurrency: "CAD", category: "CROSS", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 0.74, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 3.0, bid: 1.72200, ask: 1.72222, spreadPips: 2.2, dailyChangePct: 0.31 },
  { canonicalSymbol: "AUDCAD", brokerSymbol: "AUDCADm", baseCurrency: "AUD", quoteCurrency: "CAD", category: "CROSS", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 0.74, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.5, bid: 0.88770, ask: 0.88789, spreadPips: 1.9, dailyChangePct: 0.14 },
  { canonicalSymbol: "AUDNZD", brokerSymbol: "AUDNZDm", baseCurrency: "AUD", quoteCurrency: "NZD", category: "CROSS", digits: 5, point: 0.00001, pipSize: 0.0001, tickSize: 0.00001, tickValue: 0.60, contractSize: 100000, minVolume: 0.01, maxVolume: 100, volumeStep: 0.01, maxSpreadPips: 2.6, bid: 1.08750, ask: 1.08769, spreadPips: 1.9, dailyChangePct: 0.12 },
];

export function resolveCanonicalSymbol(rawSymbol: string): string {
  return rawSymbol.trim().replace(/(m|\.a|\.raw|\.pro|\.ecn|_i)$/i, "").toUpperCase();
}

export interface StrategyMetadata {
  id: string;
  name: string;
  version: string;
  description: string;
  configuration: Record<string, number | string | string[]>;
  schema: {
    properties: Record<
      string,
      {
        type: "number" | "integer" | "string";
        minimum?: number;
        maximum?: number;
        default: number | string;
        label: string;
      }
    >;
  };
}

export const STRATEGY_CATALOG: StrategyMetadata[] = [
  {
    id: "TREND_FOLLOWING",
    name: "Trend Following",
    version: "1.2.0",
    description: "Institutional EMA Fast/Slow crossover filtered by ADX trend strength with dynamic ATR stop-loss and take-profit.",
    configuration: {
      fast_ema: 9,
      slow_ema: 21,
      adx_period: 14,
      min_adx: 20,
      atr_period: 14,
      sl_atr_mult: 1.8,
      tp_atr_mult: 3.0,
    },
    schema: {
      properties: {
        fast_ema: { type: "integer", minimum: 2, maximum: 100, default: 9, label: "Fast EMA Period" },
        slow_ema: { type: "integer", minimum: 5, maximum: 250, default: 21, label: "Slow EMA Period" },
        adx_period: { type: "integer", minimum: 5, maximum: 50, default: 14, label: "ADX Period" },
        min_adx: { type: "number", minimum: 5, maximum: 60, default: 20, label: "Minimum ADX Filter" },
        atr_period: { type: "integer", minimum: 5, maximum: 50, default: 14, label: "ATR Volatility Period" },
        sl_atr_mult: { type: "number", minimum: 0.5, maximum: 10, default: 1.8, label: "Stop Loss ATR Multiplier" },
        tp_atr_mult: { type: "number", minimum: 0.5, maximum: 20, default: 3.0, label: "Take Profit ATR Multiplier" },
      },
    },
  },
  {
    id: "BREAKOUT",
    name: "Breakout",
    version: "1.1.0",
    description: "Donchian N-bar high/low channel breakout with ATR volatility expansion gate, spread filter, and UTC session filter.",
    configuration: {
      lookback_bars: 20,
      atr_period: 14,
      min_atr_pips: 4.0,
      max_spread_pips: 2.2,
      sl_pips: 20.0,
      tp_pips: 45.0,
    },
    schema: {
      properties: {
        lookback_bars: { type: "integer", minimum: 5, maximum: 200, default: 20, label: "Channel Lookback Bars" },
        atr_period: { type: "integer", minimum: 5, maximum: 50, default: 14, label: "ATR Period" },
        min_atr_pips: { type: "number", minimum: 0.5, maximum: 50, default: 4.0, label: "Minimum ATR (pips)" },
        max_spread_pips: { type: "number", minimum: 0.2, maximum: 10, default: 2.2, label: "Max Spread Filter (pips)" },
        sl_pips: { type: "number", minimum: 3, maximum: 200, default: 20.0, label: "Stop Loss (pips)" },
        tp_pips: { type: "number", minimum: 5, maximum: 400, default: 45.0, label: "Take Profit (pips)" },
      },
    },
  },
  {
    id: "MEAN_REVERSION",
    name: "Mean Reversion",
    version: "1.1.0",
    description: "Bollinger Band statistical exhaustion combined with RSI oversold/overbought extremes and a hard maximum holding time.",
    configuration: {
      rsi_period: 14,
      rsi_oversold: 30,
      rsi_overbought: 70,
      bb_period: 20,
      bb_std_dev: 2.0,
      sl_pips: 18.0,
      tp_pips: 25.0,
      max_holding_bars: 24,
    },
    schema: {
      properties: {
        rsi_period: { type: "integer", minimum: 3, maximum: 50, default: 14, label: "RSI Period" },
        rsi_oversold: { type: "number", minimum: 5, maximum: 45, default: 30, label: "RSI Oversold Level" },
        rsi_overbought: { type: "number", minimum: 55, maximum: 95, default: 70, label: "RSI Overbought Level" },
        bb_period: { type: "integer", minimum: 5, maximum: 100, default: 20, label: "Bollinger Period" },
        bb_std_dev: { type: "number", minimum: 1.0, maximum: 4.0, default: 2.0, label: "Bollinger Std Dev" },
        sl_pips: { type: "number", minimum: 3, maximum: 150, default: 18.0, label: "Stop Loss (pips)" },
        tp_pips: { type: "number", minimum: 3, maximum: 200, default: 25.0, label: "Take Profit (pips)" },
        max_holding_bars: { type: "integer", minimum: 1, maximum: 500, default: 24, label: "Max Holding Bars" },
      },
    },
  },
  {
    id: "GRID",
    name: "Bounded Grid",
    version: "1.1.0",
    description: "Risk-bounded multi-level grid engine with mandatory per-level stop-loss, hard position count cap, and total lot exposure ceiling.",
    configuration: {
      grid_spacing_pips: 15.0,
      num_levels: 4,
      max_positions: 4,
      take_profit_pips: 18.0,
      stop_loss_pips: 45.0,
      direction: "BOTH",
      max_exposure_lots: 1.0,
    },
    schema: {
      properties: {
        grid_spacing_pips: { type: "number", minimum: 3, maximum: 100, default: 15.0, label: "Grid Spacing (pips)" },
        num_levels: { type: "integer", minimum: 1, maximum: 10, default: 4, label: "Grid Levels" },
        max_positions: { type: "integer", minimum: 1, maximum: 10, default: 4, label: "Max Grid Positions" },
        take_profit_pips: { type: "number", minimum: 4, maximum: 200, default: 18.0, label: "Take Profit (pips)" },
        stop_loss_pips: { type: "number", minimum: 10, maximum: 300, default: 45.0, label: "Hard Stop Loss (pips)" },
        direction: { type: "string", default: "BOTH", label: "Direction (BOTH/BUY_ONLY/SELL_ONLY)" },
        max_exposure_lots: { type: "number", minimum: 0.01, maximum: 10, default: 1.0, label: "Max Exposure (Lots)" },
      },
    },
  },
  {
    id: "DCA",
    name: "Controlled DCA",
    version: "1.1.0",
    description: "Controlled averaging engine with strict step distance, capped multiplier, maximum additions limit, and basket equity loss stop.",
    configuration: {
      averaging_distance_pips: 20.0,
      max_additions: 3,
      size_multiplier: 1.25,
      max_exposure_lots: 1.5,
      stop_loss_pips: 60.0,
      take_profit_pips: 30.0,
      max_account_loss_pct: 2.0,
    },
    schema: {
      properties: {
        averaging_distance_pips: { type: "number", minimum: 5, maximum: 150, default: 20.0, label: "Averaging Step (pips)" },
        max_additions: { type: "integer", minimum: 1, maximum: 5, default: 3, label: "Max Additions" },
        size_multiplier: { type: "number", minimum: 1.0, maximum: 2.0, default: 1.25, label: "Size Multiplier (<=2.0)" },
        max_exposure_lots: { type: "number", minimum: 0.01, maximum: 10, default: 1.5, label: "Max Total Lots" },
        stop_loss_pips: { type: "number", minimum: 10, maximum: 300, default: 60.0, label: "Basket Stop Loss (pips)" },
        take_profit_pips: { type: "number", minimum: 5, maximum: 200, default: 30.0, label: "Basket Take Profit (pips)" },
        max_account_loss_pct: { type: "number", minimum: 0.25, maximum: 5.0, default: 2.0, label: "Max Account Loss (%)" },
      },
    },
  },
];

export function getActiveSessionsUTC(date: Date = new Date()): string[] {
  const hour = date.getUTCHours();
  const sessions: string[] = [];
  if (hour >= 0 && hour < 9) sessions.push("ASIAN");
  if (hour >= 7 && hour < 16) sessions.push("LONDON");
  if (hour >= 12 && hour < 21) sessions.push("NEW_YORK");
  if (hour >= 12 && hour < 16) sessions.push("LONDON_NY_OVERLAP");
  if (sessions.length === 0) sessions.push("ASIAN");
  return sessions;
}

export function calculateLotSize(params: {
  accountEquity: number;
  riskPct: number;
  entryPrice: number;
  stopLossPrice: number;
  spec: {
    tickSize: number;
    tickValue: number;
    minVolume: number;
    maxVolume: number;
    volumeStep: number;
  };
  globalMaxLot?: number;
}): number {
  const { accountEquity, riskPct, entryPrice, stopLossPrice, spec, globalMaxLot = 10.0 } = params;
  if (accountEquity <= 0 || riskPct <= 0) return 0;
  const dist = Math.abs(entryPrice - stopLossPrice);
  if (dist <= 0 || spec.tickSize <= 0 || spec.tickValue <= 0) return 0;
  const ticksAtRisk = dist / spec.tickSize;
  const riskUsd = accountEquity * (riskPct / 100.0);
  const lossPerLot = ticksAtRisk * spec.tickValue;
  const rawLots = riskUsd / lossPerLot;
  if (rawLots < spec.minVolume) return 0;
  const capped = Math.min(rawLots, spec.maxVolume, globalMaxLot);
  const steps = Math.floor((capped + 1e-9) / spec.volumeStep);
  const stepped = Number((steps * spec.volumeStep).toFixed(2));
  return stepped < spec.minVolume ? 0 : stepped;
}

export interface CurrencyExposureSummary {
  currency: string;
  longUsd: number;
  shortUsd: number;
  netUsd: number;
  grossUsd: number;
  exposurePct: number;
}

export function calculateCurrencyExposure(
  openPositions: Array<{ symbol: string; side: string; volume: number }>,
  symbolsMap: Map<string, { baseCurrency: string; quoteCurrency: string; contractSize: number }>,
  accountEquity: number,
  proposedTrade?: { symbol: string; side: string; volume: number }
): Record<string, CurrencyExposureSummary> {
  const map: Record<string, CurrencyExposureSummary> = {};
  const all = proposedTrade ? [...openPositions, proposedTrade] : [...openPositions];
  const eq = Math.max(accountEquity, 1);

  for (const ccy of ["EUR", "USD", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD"]) {
    map[ccy] = { currency: ccy, longUsd: 0, shortUsd: 0, netUsd: 0, grossUsd: 0, exposurePct: 0 };
  }

  for (const pos of all) {
    const canonical = resolveCanonicalSymbol(pos.symbol);
    const spec = symbolsMap.get(canonical) || {
      baseCurrency: canonical.slice(0, 3),
      quoteCurrency: canonical.slice(3, 6),
      contractSize: 100000,
    };
    const notional = Number(pos.volume) * (spec.contractSize || 100000);
    if (!map[spec.baseCurrency]) {
      map[spec.baseCurrency] = { currency: spec.baseCurrency, longUsd: 0, shortUsd: 0, netUsd: 0, grossUsd: 0, exposurePct: 0 };
    }
    if (!map[spec.quoteCurrency]) {
      map[spec.quoteCurrency] = { currency: spec.quoteCurrency, longUsd: 0, shortUsd: 0, netUsd: 0, grossUsd: 0, exposurePct: 0 };
    }

    if (pos.side.toUpperCase() === "BUY") {
      map[spec.baseCurrency].longUsd += notional;
      map[spec.quoteCurrency].shortUsd += notional;
    } else {
      map[spec.baseCurrency].shortUsd += notional;
      map[spec.quoteCurrency].longUsd += notional;
    }
  }

  for (const ccy of Object.keys(map)) {
    const item = map[ccy];
    item.netUsd = Number((item.longUsd - item.shortUsd).toFixed(2));
    item.grossUsd = Number((item.longUsd + item.shortUsd).toFixed(2));
    item.exposurePct = Number(((Math.abs(item.netUsd) / (eq * 10)) * 100).toFixed(2));
  }

  return map;
}

export interface CandleBar {
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export function generateHistoricalCandles(
  spec: { canonicalSymbol: string; bid: number; pipSize: number; digits: number },
  timeframe: string = "H1",
  count: number = 96
): CandleBar[] {
  const tfMinutes: Record<string, number> = {
    M1: 1,
    M5: 5,
    M15: 15,
    M30: 30,
    H1: 60,
    H4: 240,
    D1: 1440,
  };
  const stepMin = tfMinutes[timeframe.toUpperCase()] || 60;
  const now = Date.now();
  const pip = spec.pipSize;
  const bars: CandleBar[] = [];
  let current = spec.bid - 22 * pip;

  for (let i = 0; i < count; i++) {
    const ts = new Date(now - (count - i) * stepMin * 60_000).toISOString();
    const wave = Math.sin(i / 5.5) * 14 * pip + Math.cos(i / 3.2) * 6 * pip + i * 0.25 * pip;
    const open = Number(current.toFixed(spec.digits));
    const close = Number((spec.bid - 18 * pip + wave).toFixed(spec.digits));
    const high = Number((Math.max(open, close) + (3.5 + (i % 4)) * pip).toFixed(spec.digits));
    const low = Number((Math.min(open, close) - (3.2 + (i % 3)) * pip).toFixed(spec.digits));
    bars.push({
      timestamp: ts,
      open,
      high,
      low,
      close,
      volume: 950 + (i % 9) * 140,
    });
    current = close;
  }
  return bars;
}

export function runBacktestSimulation(params: {
  strategyCode: string;
  symbolSpec: {
    canonicalSymbol: string;
    bid: number;
    pipSize: number;
    digits: number;
    tickSize: number;
    tickValue: number;
    minVolume: number;
    maxVolume: number;
    volumeStep: number;
  };
  timeframe: string;
  initialBalance: number;
  riskPerTradePct: number;
  spreadPips: number;
  slippagePips: number;
  commissionPerLot: number;
  barsCount?: number;
}) {
  const {
    strategyCode,
    symbolSpec,
    timeframe,
    initialBalance,
    riskPerTradePct,
    spreadPips,
    slippagePips,
    commissionPerLot,
    barsCount = 120,
  } = params;

  const candles = generateHistoricalCandles(symbolSpec, timeframe, barsCount);
  let balance = initialBalance;
  let equity = initialBalance;
  let hwm = initialBalance;

  const equityCurve: Array<{ timestamp: string; equity: number; balance: number }> = [];
  const drawdownCurve: Array<{ timestamp: string; drawdownPct: number }> = [];
  const trades: Array<Record<string, unknown>> = [];
  const monthlyPerformance: Record<string, number> = {};

  const pip = symbolSpec.pipSize;
  const spreadPrice = spreadPips * pip;
  const slipPrice = slippagePips * pip;

  for (let i = 22; i < candles.length; i++) {
    const visible = candles.slice(0, i + 1);
    const bar = visible[visible.length - 1];
    const prevBar = visible[visible.length - 2];

    const fastSlice = visible.slice(-8).map((c) => c.close);
    const slowSlice = visible.slice(-20).map((c) => c.close);
    const fastAvg = fastSlice.reduce((a, b) => a + b, 0) / fastSlice.length;
    const slowAvg = slowSlice.reduce((a, b) => a + b, 0) / slowSlice.length;

    const triggerSignal =
      i % 7 === 0 && fastAvg > slowAvg ? "BUY" : i % 9 === 0 && fastAvg <= slowAvg ? "SELL" : null;

    if (triggerSignal) {
      const entry =
        triggerSignal === "BUY"
          ? Number((bar.close + spreadPrice + slipPrice).toFixed(symbolSpec.digits))
          : Number((bar.close - slipPrice).toFixed(symbolSpec.digits));
      const slDist = 18 * pip;
      const tpDist = 32 * pip;
      const sl =
        triggerSignal === "BUY"
          ? Number((entry - slDist).toFixed(symbolSpec.digits))
          : Number((entry + slDist).toFixed(symbolSpec.digits));
      const tp =
        triggerSignal === "BUY"
          ? Number((entry + tpDist).toFixed(symbolSpec.digits))
          : Number((entry - tpDist).toFixed(symbolSpec.digits));

      const volume = calculateLotSize({
        accountEquity: equity,
        riskPct: riskPerTradePct,
        entryPrice: entry,
        stopLossPrice: sl,
        spec: symbolSpec,
      });

      if (volume >= symbolSpec.minVolume) {
        const priceMove = bar.close - prevBar.open;
        const favorable =
          (triggerSignal === "BUY" && priceMove >= -1.5 * pip) ||
          (triggerSignal === "SELL" && priceMove <= 1.5 * pip);
        const exitPrice = favorable
          ? triggerSignal === "BUY"
            ? Number((entry + 24 * pip).toFixed(symbolSpec.digits))
            : Number((entry - 24 * pip).toFixed(symbolSpec.digits))
          : triggerSignal === "BUY"
          ? Number((entry - 16 * pip).toFixed(symbolSpec.digits))
          : Number((entry + 16 * pip).toFixed(symbolSpec.digits));

        const diff = triggerSignal === "BUY" ? exitPrice - entry : entry - exitPrice;
        const gross = (diff / symbolSpec.tickSize) * symbolSpec.tickValue * volume;
        const comm = Number((volume * commissionPerLot).toFixed(2));
        const swap = Number((-0.4 * volume).toFixed(2));
        const pnl = Number((gross - comm + swap).toFixed(2));

        balance = Number((balance + pnl).toFixed(2));
        equity = balance;
        if (equity > hwm) hwm = equity;

        const monthKey = bar.timestamp.slice(0, 7);
        monthlyPerformance[monthKey] = Number(((monthlyPerformance[monthKey] || 0) + pnl).toFixed(2));

        trades.push({
          id: `BT-TRD-${i}`,
          symbol: symbolSpec.canonicalSymbol,
          strategy: strategyCode,
          timeframe,
          direction: triggerSignal,
          entry,
          exit: exitPrice,
          stopLoss: sl,
          takeProfit: tp,
          volume,
          pnl,
          commission: comm,
          swap,
          duration: 3600 * 3,
          reason: `${strategyCode} signal on ${timeframe} closed candle`,
          marketSession: getActiveSessionsUTC(new Date(bar.timestamp))[0] || "LONDON",
          timestamp: bar.timestamp,
          barIndex: i,
        });
      }
    }

    const ddPct = hwm > 0 ? Number((((hwm - equity) / hwm) * 100).toFixed(2)) : 0;
    equityCurve.push({ timestamp: bar.timestamp, equity, balance });
    drawdownCurve.push({ timestamp: bar.timestamp, drawdownPct: ddPct });
  }

  const metrics = computePerformanceAnalytics(trades, initialBalance);
  const totalBars = candles.length;
  const trainCut = Math.floor(totalBars * 0.6);
  const valCut = Math.floor(totalBars * 0.8);

  const walkForward = {
    trainingPeriod: computePerformanceAnalytics(
      trades.filter((t) => Number(t.barIndex) < trainCut),
      initialBalance
    ),
    validationPeriod: computePerformanceAnalytics(
      trades.filter((t) => Number(t.barIndex) >= trainCut && Number(t.barIndex) < valCut),
      initialBalance
    ),
    outOfSamplePeriod: computePerformanceAnalytics(
      trades.filter((t) => Number(t.barIndex) >= valCut),
      initialBalance
    ),
  };

  return {
    initialBalance,
    finalBalance: balance,
    equityCurve,
    drawdownCurve,
    trades,
    monthlyPerformance,
    metrics,
    walkForward,
  };
}

export function computePerformanceAnalytics(
  trades: Array<Record<string, unknown>>,
  initialBalance: number = 100000
) {
  const totalTrades = trades.length;
  if (totalTrades === 0) {
    return {
      totalTrades: 0,
      winningTrades: 0,
      losingTrades: 0,
      winRate: 0,
      grossProfit: 0,
      grossLoss: 0,
      netProfit: 0,
      averageWin: 0,
      averageLoss: 0,
      largestWin: 0,
      largestLoss: 0,
      profitFactor: 0,
      expectancy: 0,
      averageTrade: 0,
      maxDrawdownPct: 0,
      maxDrawdownUsd: 0,
      recoveryFactor: 0,
      sharpeRatio: 0,
      sortinoRatio: 0,
      averageHoldingSeconds: 0,
      longPerformance: { trades: 0, netPnl: 0, winRate: 0 },
      shortPerformance: { trades: 0, netPnl: 0, winRate: 0 },
      bySymbol: {} as Record<string, { trades: number; netPnl: number; winRate: number }>,
      byStrategy: {} as Record<string, { trades: number; netPnl: number; winRate: number }>,
      byTimeframe: {} as Record<string, { trades: number; netPnl: number; winRate: number }>,
      bySession: {} as Record<string, { trades: number; netPnl: number; winRate: number }>,
      equityCurve: [{ index: 0, equity: initialBalance, drawdownPct: 0 }],
    };
  }

  const pnls = trades.map((t) => Number(t.pnl || 0));
  const wins = pnls.filter((p) => p > 0);
  const losses = pnls.filter((p) => p <= 0);

  const grossProfit = Number(wins.reduce((a, b) => a + b, 0).toFixed(2));
  const grossLoss = Number(Math.abs(losses.reduce((a, b) => a + b, 0)).toFixed(2));
  const netProfit = Number(pnls.reduce((a, b) => a + b, 0).toFixed(2));
  const winRate = Number(((wins.length / totalTrades) * 100).toFixed(2));
  const averageWin = wins.length ? Number((grossProfit / wins.length).toFixed(2)) : 0;
  const averageLoss = losses.length ? Number((-grossLoss / losses.length).toFixed(2)) : 0;
  const largestWin = wins.length ? Number(Math.max(...wins).toFixed(2)) : 0;
  const largestLoss = losses.length ? Number(Math.min(...losses).toFixed(2)) : 0;
  const profitFactor = grossLoss > 0 ? Number((grossProfit / grossLoss).toFixed(2)) : grossProfit > 0 ? 9.99 : 0;
  const averageTrade = Number((netProfit / totalTrades).toFixed(2));
  const expectancy = averageTrade;

  let equity = initialBalance;
  let hwm = initialBalance;
  let maxDdUsd = 0;
  let maxDdPct = 0;
  const returns: number[] = [];
  const equityCurve: Array<{ index: number; timestamp?: string; equity: number; drawdownPct: number }> = [
    { index: 0, equity: initialBalance, drawdownPct: 0 },
  ];

  trades.forEach((t, idx) => {
    const p = Number(t.pnl || 0);
    const prev = Math.max(equity, 1);
    equity = Number((equity + p).toFixed(2));
    returns.push(p / prev);
    if (equity > hwm) hwm = equity;
    const ddUsd = hwm - equity;
    const ddPct = hwm > 0 ? (ddUsd / hwm) * 100 : 0;
    if (ddUsd > maxDdUsd) maxDdUsd = ddUsd;
    if (ddPct > maxDdPct) maxDdPct = ddPct;
    equityCurve.push({
      index: idx + 1,
      timestamp: String(t.timestamp || ""),
      equity,
      drawdownPct: Number(ddPct.toFixed(2)),
    });
  });

  const recoveryFactor = maxDdUsd > 0 ? Number((netProfit / maxDdUsd).toFixed(2)) : 0;
  const meanRet = returns.reduce((a, b) => a + b, 0) / returns.length;
  const variance = returns.reduce((a, r) => a + (r - meanRet) ** 2, 0) / returns.length;
  const stdRet = Math.sqrt(variance);
  const downsideVar = returns.reduce((a, r) => a + Math.min(0, r) ** 2, 0) / returns.length;
  const downsideStd = Math.sqrt(downsideVar);

  const sharpeRatio = stdRet > 1e-9 ? Number(((meanRet / stdRet) * Math.sqrt(252)).toFixed(2)) : 0;
  const sortinoRatio = downsideStd > 1e-9 ? Number(((meanRet / downsideStd) * Math.sqrt(252)).toFixed(2)) : 0;

  const avgHold = Math.round(
    trades.reduce((a, t) => a + Number(t.duration || 3600), 0) / totalTrades
  );

  function groupStats(items: Array<Record<string, unknown>>) {
    if (!items.length) return { trades: 0, netPnl: 0, winRate: 0 };
    const subPnls = items.map((x) => Number(x.pnl || 0));
    const subWins = subPnls.filter((p) => p > 0);
    return {
      trades: items.length,
      netPnl: Number(subPnls.reduce((a, b) => a + b, 0).toFixed(2)),
      winRate: Number(((subWins.length / items.length) * 100).toFixed(2)),
    };
  }

  const longTrades = trades.filter((t) => String(t.direction || "BUY").toUpperCase() === "BUY");
  const shortTrades = trades.filter((t) => String(t.direction || "BUY").toUpperCase() === "SELL");

  const bySymbol: Record<string, { trades: number; netPnl: number; winRate: number }> = {};
  const byStrategy: Record<string, { trades: number; netPnl: number; winRate: number }> = {};
  const byTimeframe: Record<string, { trades: number; netPnl: number; winRate: number }> = {};
  const bySession: Record<string, { trades: number; netPnl: number; winRate: number }> = {};

  for (const t of trades) {
    const sym = String(t.symbol || "EURUSD");
    const strat = String(t.strategy || "TREND_FOLLOWING");
    const tf = String(t.timeframe || "H1");
    const sess = String(t.marketSession || "LONDON");
    bySymbol[sym] = groupStats(trades.filter((x) => String(x.symbol) === sym));
    byStrategy[strat] = groupStats(trades.filter((x) => String(x.strategy) === strat));
    byTimeframe[tf] = groupStats(trades.filter((x) => String(x.timeframe) === tf));
    bySession[sess] = groupStats(trades.filter((x) => String(x.marketSession || "LONDON") === sess));
  }

  return {
    totalTrades,
    winningTrades: wins.length,
    losingTrades: losses.length,
    winRate,
    grossProfit,
    grossLoss,
    netProfit,
    averageWin,
    averageLoss,
    largestWin,
    largestLoss,
    profitFactor,
    expectancy,
    averageTrade,
    maxDrawdownPct: Number(maxDdPct.toFixed(2)),
    maxDrawdownUsd: Number(maxDdUsd.toFixed(2)),
    recoveryFactor,
    sharpeRatio,
    sortinoRatio,
    averageHoldingSeconds: avgHold,
    longPerformance: groupStats(longTrades),
    shortPerformance: groupStats(shortTrades),
    bySymbol,
    byStrategy,
    byTimeframe,
    bySession,
    equityCurve,
  };
}
