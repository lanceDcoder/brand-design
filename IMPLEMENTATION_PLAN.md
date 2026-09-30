# IMPLEMENTATION PLAN — PERSONAL FOREX TRADING PLATFORM

## Phase Checklist & Status

- [x] **PHASE 1 — FOUNDATION**
  - Project structure (`app/`, `tests/`, `scripts/`, `src/db/`, `src/lib/forex/`, `src/app/api/`)
  - Configuration management & `.env.example`
  - Relational database schema (Accounts, Symbols, Strategies, Bots, Signals, Orders, Positions, Trades, BacktestRuns, RiskEvents, AuditLogs)
  - Structured category-separated logging (`application`, `trading`, `risk`, `execution`, `MT5`, `database`, `security`, `audit`)
  - Health endpoint (`/api/health`)

- [x] **PHASE 2 — MARKET DATA & SYMBOL REGISTRY**
  - Canonical vs. Broker symbol mapping (`EURUSD` ↔ `EURUSDm`, `EURUSD.a`, `EURUSD.raw`)
  - 20 pre-configured Forex pairs (7 Majors + 13 Crosses) with accurate `digits`, `point`, `tick_size`, `tick_value`, `min_volume`, `max_volume`, `volume_step`
  - Multi-timeframe OHLCV candles (`M1`, `M5`, `M15`, `M30`, `H1`, `H4`, `D1`)
  - Stale tick detection & UTC session classification (`ASIAN`, `LONDON`, `NEW_YORK`, `OVERLAP`)

- [x] **PHASE 3 — STRATEGY ENGINE**
  - Common `BaseStrategy` interface & `StrategyRegistry` with dynamic configuration schemas
  - `TrendFollowingStrategy` (EMA fast/slow + ADX + ATR stops)
  - `BreakoutStrategy` (Donchian high/low lookback + ATR + spread & session filters)
  - `MeanReversionStrategy` (Bollinger Bands + RSI + max holding period)
  - `GridStrategy` (Bounded grid levels + spacing + max exposure + mandatory SL)
  - `DCAStrategy` (Controlled averaging distance + max additions + capped multiplier + max loss stop)

- [x] **PHASE 4 — RISK ENGINE**
  - Contract-aware position sizing using `tick_size`, `tick_value`, `volume_step`
  - Currency-by-currency exposure calculator (`EUR`, `USD`, `GBP`, `JPY`, `CHF`, `AUD`, `CAD`, `NZD`)
  - Daily loss limit tracker & auto-pause trigger
  - Equity High-Water Mark (HWM) drawdown circuit breaker
  - Spread protection, free margin guard, max positions (bot vs. global stricter wins)
  - Global Emergency Stop (`EMERGENCY_STOP`)

- [x] **PHASE 5 — EXECUTION ENGINE & MT5 ADAPTER**
  - Dedicated `MT5Adapter` isolating broker APIs from application services
  - Idempotency registry preventing duplicate order submission
  - Order state machine & fill handler
  - Broker vs. Database Reconciliation engine & startup recovery checks

- [x] **PHASE 6 — BACKTESTING & WALK-FORWARD ENGINE**
  - Strict bar-by-bar simulation with zero look-ahead bias
  - Spread, slippage, commission, and swap modeling
  - Walk-Forward validation support (`TRAIN` / `VALIDATION` / `OUT_OF_SAMPLE` split metrics)
  - Equity curve, drawdown curve, monthly returns, Sharpe, Sortino, Profit Factor, Expectancy

- [x] **PHASE 7 & 8 — PAPER & DEMO TRADING PIPELINE**
  - Live tick evaluation pipeline running active bots end-to-end (`Market Data → Strategy → Signal → Risk Engine → Execution → Position → Trade Journal → Performance`)
  - Explicit `PAPER` and `DEMO` labeling and isolated execution paths

- [x] **PHASE 9 — PROFESSIONAL TERMINAL DASHBOARD**
  - 13 operational views: Overview, Bots (+ 8-Step Creation Wizard), Markets, Positions, Orders, Trades (Journal), Strategies, Backtests, Risk, Performance, Logs, System Health, Settings

- [x] **PHASE 10 — LIVE TRADING SAFEGUARDS & 25 FAILURE SCENARIO TESTS**
  - Multi-gate LIVE unlock protocol (disabled by default)
  - Automated test suite verifying all 25 failure scenarios
