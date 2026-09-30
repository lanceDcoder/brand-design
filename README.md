# Personal Forex Trading Platform (MT5 Quant Terminal)

## Live market terminal

The home page now uses real MT5 or OANDA broker data. See [BROKER_SETUP.md](BROKER_SETUP.md) for account setup, local bridge commands and connection limits. No database is required for the live view. The legacy dashboard is at `/simulation`; its prices, accounts and orders are synthetic. Real broker access is currently read-only, and the old LIVE unlock endpoint is disabled.

A personal, institutional-grade automated Forex trading platform featuring a **MetaTrader 5 (MT5) Adapter**, **5-Strategy Quantitative Engine**, **15-Gate Risk & Currency Exposure Engine**, **Idempotent Execution & Reconciliation Service**, **Zero-Lookahead Backtester with Walk-Forward Analysis**, **Trade Journal**, and **Tactical Web Dashboard**.

> **SAFETY NOTICE**: `LIVE` trading is **DISABLED BY DEFAULT**. The platform boots in `DEMO` / `PAPER` mode and enforces multi-layered risk safeguards before any live order can ever be enabled.

---

## 1. Quick Start & Installation

### Prerequisites
- **Python**: 3.11+ / 3.12+
- **Node.js**: 20+ (for the Next.js Web Terminal Dashboard)
- **PostgreSQL**: 15+ (configured via `DATABASE_URL` in `.env`, with SQLite fallback for standalone Python CLI/tests)
- **MetaTrader 5 Terminal** *(Windows only for live/demo terminal bridge; automatic simulation adapter on Linux/macOS or when MT5 is offline)*

### Windows PowerShell Setup

```powershell
# 1. Create and activate Python virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install Python dependencies (includes MetaTrader5 on Windows)
pip install -r requirements.txt

# 3. Configure environment variables
Copy-Item .env.example .env

# 4. Run the Python test suite (including all 25 failure scenarios)
pytest -v

# 5. Install Node dependencies & push database schema
npm install
npx drizzle-kit push

# 6. Start the Web Terminal Dashboard
npm run dev
```

### Linux / macOS Cross-Platform Setup

```bash
# 1. Install Python dependencies
python3 -m pip install -r requirements.txt

# 2. Configure environment variables
cp .env.example .env

# 3. Run the Python quantitative & failure-scenario test suite
pytest -v

# 4. Push PostgreSQL schema and start fullstack terminal
npx drizzle-kit push
npm run build
npm run start
```

---

## 2. Environment Modes

| Mode | Market Data | Order Execution | Safeguards |
| :--- | :--- | :--- | :--- |
| `BACKTEST` | Historical OHLCV candles | Bar-by-bar simulator with spread, slippage, commission | Look-ahead bias prevention, full risk rules |
| `PAPER` | Live/Simulated streaming ticks | Internal Paper Execution Simulator (never sent to broker) | Full risk engine + currency exposure limits |
| `DEMO` | MT5 Demo Account / Sim Bridge | Sent to MT5 Demo Account | Full risk engine + reconciliation |
| `LIVE` | MT5 Live Account | Sent to MT5 Live Broker | **Disabled by default**. Requires explicit `.env` flag, account verification, risk checks, and confirmation token |

---

## 3. Broker Symbol Mapping

Forex brokers frequently use suffixes (`EURUSDm`, `EURUSD.a`, `EURUSD.raw`).
The Symbol Registry separates:
- `canonical_symbol`: `EURUSD` (used by strategies, risk engine, currency exposure calculator, and analytics)
- `broker_symbol`: `EURUSDm` (used exclusively by the MT5 Adapter when querying ticks or sending orders)

---

## 4. Running Tests

```bash
# Run all unit, strategy, risk, execution, backtesting, and 25 failure-scenario tests
pytest -v

# Run Flask standalone API server (optional CLI mode)
python3 scripts/run.py
```
