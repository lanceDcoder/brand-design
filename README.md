# Deriv Boom 1000 Demo Bot

This project connects a local dashboard to one Deriv demo market: **Boom 1000 Index (`BOOM1000`)**. It submits multiplier trades only (`MULTUP` or `MULTDOWN`). Other symbols and strategy choices are not available in the trading engine.

## Strategy

The bot aggregates the live Boom 1000 tick stream into completed 15-minute, 1-hour, and 4-hour bars. It looks for a 20-bar support/resistance break, requires two consecutive 15-minute closes beyond the level, and checks EMA 9/21 alignment across all three timeframes. The configured concurrent-position ceiling is 1,001, while daily-loss and total-exposure limits can block entries earlier. The selected stop loss and take profit are sent to Deriv as broker-managed multiplier limits.

These rules adapt general breakout ideas from the supplied plan. The plan described currency/gold markets and does not validate Boom 1000 performance. The current parameters have not been empirically optimized or backtested here; no profit is guaranteed. Keep the bot on a demo account and review the results before changing its risk settings.

Defaults are a $1 stake, 100x multiplier (the lowest value accepted by the checked Deriv demo account), $0.50 stop loss, $1.00 take profit, a 1,001 concurrent-position ceiling, a $100 daily-loss limit, and a $500 total-exposure limit. The loss and exposure limits can block entries before the position ceiling. Multiplier exposure depends on market movement; these settings are not a promise of an exact dollar loss or profit.

## Run locally (Docker is not required)

### Backend

From PowerShell:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set the required private values in `backend/.env`, including `DATABASE_URL` (Supabase is supported), `SECRET_KEY`, `FERNET_KEY`, and the Deriv app ID. Do not share or commit that file. Generate a Fernet key with:

```powershell
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Then start the API from the `backend` directory:

```powershell
$env:DEBUG = "false"
.\.venv\Scripts\python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8001
```

### Frontend

In another PowerShell window:

```powershell
cd frontend
npm install
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open `http://127.0.0.1:3000`. The frontend API default points to `http://127.0.0.1:8001`.

## Starting the bot

Use a Deriv demo account and a token with trade permission. Enter the matching demo account ID and token in the dashboard. Startup authenticates the account, reconciles open positions, verifies BOOM1000 multiplier availability, and checks quotes for both directions before allowing entries. The dashboard can pause or stop the bot.

The API resumes a previously saved demo bot when its persisted trading-enabled flag is set. Pause the bot before restarting the API if you do not want it to resume.

An uncertain order blocks new entries until it is reconciled. Do not submit another order or restart around an unresolved order. Never paste tokens into chat or source control.

## What the dashboard shows

The dashboard is fixed to BOOM1000 and the single confirmed-breakout strategy. While connected, it shows live ticks, completed bars by timeframe, signals, settled outcomes, balance, exposure, and risk limits.
