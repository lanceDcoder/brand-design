# ARCHITECTURE — PERSONAL FOREX TRADING PLATFORM

## 1. Architectural Philosophy

This platform is a **single-user, institutional-grade personal Forex trading system** engineered with **reliability and capital preservation first, profitability second**.

Key architectural invariants:
1. **Strict Separation of Concerns**: Strategies generate signals (`BUY`, `SELL`, `EXIT`, `HOLD`) with reasoning and suggested SL/TP. Strategies **never** submit orders directly.
2. **Mandatory Risk Gatekeeper**: Every proposed trade must pass through the **Risk Engine** before reaching the **Execution Engine**. Both bot-level and global account-level limits are evaluated; **the stricter rule always wins**.
3. **Broker Decoupling via MT5 Adapter**: The application never leaks raw MetaTrader 5 C-structs or terminal-specific types into domain services. `MT5Adapter` normalizes ticks, candles, account state, orders, and positions, and transparently falls back to a deterministic `MT5SimulationTerminal` when running in `PAPER`, `BACKTEST`, or on non-Windows hosts without a live MT5 terminal.
4. **Canonical vs. Broker Symbol Mapping**: Strategies and risk rules reference canonical pairs (e.g., `EURUSD`), while the Symbol Registry translates to broker-specific symbols (`EURUSDm`, `EURUSD.a`, `EURUSD.raw`).
5. **Idempotent Execution & State Reconciliation**: Every signal and execution request carries a unique deterministic UUID (`signal_id`, `execution_request_id`). The Reconciliation Service compares internal DB positions/orders against MT5 broker state and flags discrepancies without blindly overwriting state.
6. **LIVE Mode Disabled by Default**: The system defaults to `DEMO` / `PAPER` mode. Transitioning to `LIVE` requires passing a 7-point safety gate (explicit configuration flag, account verification, risk limit validation, active SL enforcement, healthy reconciliation, non-breached drawdown/daily loss, and explicit confirmation phrase).

---

## 2. High-Level Component Diagram

```text
                       WEB TERMINAL DASHBOARD
              (Next.js App Router + Tactical Dark UI)
                                 │
                                 ▼
                    REST API LAYER (/api/* & Flask)
                                 │
                                 ▼
                           BOT MANAGER
                (Lifecycle, Isolation, Config Versioning)
                                 │
               ┌─────────────────┴─────────────────┐
               ▼                                   ▼
        STRATEGY ENGINE                      RISK ENGINE
  (Trend, Breakout, MeanRev,          (Position Sizing, Currency Exposure,
        Grid, DCA)                     Daily Loss, Drawdown, Spread, Session)
               │                                   │
               └─────────────────┬─────────────────┘
                                 ▼
                        EXECUTION ENGINE
             (Idempotency, Order State Machine, Fill Handler)
                                 │
                                 ▼
                          MT5 ADAPTER
          (Normalized DTOs / Auto-Reconnect / Sim Fallback)
                                 │
                                 ▼
              METATRADER 5 TERMINAL / BROKER SERVER
```

---

## 3. Core Subsystems

### 3.1 Symbol Registry & Market Data (`app/mt5/symbols.py`, `src/lib/forex/symbols.ts`)
- Supports 7 Major Pairs (`EURUSD`, `GBPUSD`, `USDJPY`, `USDCHF`, `AUDUSD`, `USDCAD`, `NZDUSD`) and 13 Cross Pairs (`EURGBP`, `EURJPY`, `EURCHF`, `GBPJPY`, `GBPCHF`, `AUDJPY`, `CADJPY`, `CHFJPY`, `EURNZD`, `GBPAUD`, `GBPCAD`, `AUDCAD`, `AUDNZD`), plus custom user-registered symbols.
- Maps `canonical_symbol` ↔ `broker_symbol` (suffixes such as `m`, `.a`, `.raw`).
- Tracks `digits`, `point`, `tick_size`, `tick_value`, `contract_size`, `min_volume`, `max_volume`, `volume_step`.
- Detects stale ticks (`tick_age > STALE_TICK_THRESHOLD_SECONDS`) and blocks signal generation on stale prices.

### 3.2 Strategy Engine (`app/strategies/`, `src/lib/forex/strategies.ts`)
- All strategies inherit from `BaseStrategy` and return a standardized `StrategySignal`.
- **No Look-Ahead Bias**: Strategies receive only closed candles up to index `t` (`candles[:t+1]`).
- Built-in strategies with full JSON Schema introspection:
  1. **Trend Following (`TREND_FOLLOWING`)**: Fast/Slow EMA crossover + ADX trend strength filter + ATR stop-loss & take-profit multipliers.
  2. **Breakout (`BREAKOUT`)**: Configurable N-bar high/low channel breakout + ATR volatility filter + spread & session filter.
  3. **Mean Reversion (`MEAN_REVERSION`)**: Bollinger Band deviation + RSI oversold/overbought exhaustion + max holding time.
  4. **Grid (`GRID`)**: Bounded symmetric or directional grid with strict `max_positions`, `max_exposure_lots`, mandatory stop-loss, and grid spacing validation.
  5. **DCA (`DCA`)**: Bounded dollar-cost averaging with `averaging_distance_pips`, `max_additions`, capped `size_multiplier`, and hard account equity stop.

### 3.3 Risk Engine (`app/risk/`, `src/lib/forex/risk.ts`)
Evaluates every trade across 15 sequential gates:
1. Emergency Stop check
2. Bot lifecycle status check
3. Environment & LIVE mode safeguard verification
4. Stale market data check
5. Trading session restriction check (UTC timezone-aware: Asian, London, New York, Overlap)
6. Stop-Loss mandatory presence & minimum distance check
7. Take-Profit sanity validation
8. Spread protection (`current_spread_pips <= min(bot.max_spread, global.max_spread)`)
9. Daily Loss limit check (`realized + unrealized + swap + commission`)
10. Maximum Account Drawdown check from Equity High-Water Mark (HWM)
11. Maximum Open Positions (Global & Bot-level)
12. Maximum Positions per Symbol
13. Margin & Free Margin protection
14. **Currency Exposure Decomposition**: Decomposes every open position + proposed trade into base and quote currency exposure (`EUR`, `USD`, `GBP`, `JPY`, `CHF`, `AUD`, `CAD`, `NZD`) and rejects trades breaching `max_currency_exposure_pct`.
15. **Contract-Aware Position Sizing**:
    $$\text{Risk Amount} = \text{Equity} \times \min(\text{Bot Risk \%}, \text{Global Max Risk \%})$$
    $$\text{Ticks at Risk} = \frac{|\text{Entry} - \text{Stop Loss}|}{\text{Tick Size}}$$
    $$\text{Raw Volume} = \frac{\text{Risk Amount}}{\text{Ticks at Risk} \times \text{Tick Value}}$$
    Clamped to `[min_volume, min(max_volume, global_max_lot)]` and stepped down to nearest `volume_step`.

### 3.4 Execution Engine & Reconciliation (`app/execution/`, `src/lib/forex/execution.ts`)
- Enforces idempotency via `signal_id` and `execution_request_id`.
- Manages full order state machine (`CREATED` → `VALIDATING` → `SUBMITTED` → `ACCEPTED` → `FILLED` / `REJECTED` / `CANCELLED` / `FAILED`).
- Reconciles internal database state against MT5 broker state and records any discrepancies (`MISSING_IN_DB`, `MISSING_AT_BROKER`, `VOLUME_MISMATCH`, `SL_TP_MISMATCH`).
