# Deriv Grid Bot - Automated Trading Platform

An automated, real-time algorithmic trading web application that connects to the Deriv Broker API, executes demo trades based on a Grid strategy, enforces strict risk management guardrails, and provides a modern web dashboard for live monitoring and control.

---

## ⚠️ Important Disclaimers

- **Demo Only**: This project is designed for demo accounts only. Live trading is disabled by default.
- **No Financial Advice**: This is an educational/research project. Trading involves risk of loss.
- **Not Guaranteed Profitable**: Automation does not guarantee profitability. Test thoroughly on demo before considering live use.
- **Use at Your Own Risk**: The authors are not responsible for any financial losses.

---

## Architecture & Corrections Applied

This project incorporates all corrections from the architectural review:

### 1. ✅ Defined Trading Strategy (Correction #1)
**Grid Strategy for Deriv CALL/PUT contracts** with exact, testable rules:
- **Entry**: Price crosses a grid level → generate CALL (below) or PUT (above) signal
- **Exit**: Contracts expire naturally (fixed duration in ticks)
- **Sizing**: Fixed stake per contract, all risk checks must pass
- **Cooldown**: Each level has a configurable cooldown to prevent rapid re-triggers
- **Parameters**: Configurable levels, spacing, duration, stake

See `backend/app/trading/strategy.py` for the complete specification.

### 2. ✅ Realistic Timing (Correction #2)
- No "instantaneous" or "microsecond" promises
- Uses broker event timestamps for settlement
- Stale data detection blocks new entries when tick feed is delayed
- Configurable thresholds (`STALE_DATA_THRESHOLD_SECONDS`)

### 3. ✅ Duplicate Trade Prevention (Correction #3)
- Every order gets a unique `correlation_id`
- Persistent order state in database with explicit states:
  - `PENDING` → `SUBMITTED` → `CONFIRMED` → `FILLED` → `WON`/`LOST`
  - **`UNKNOWN`** state for submission outcome uncertainty
- Sent requests tracked in `_sent_buy_requests` set for deduplication
- UNKNOWN orders are **never** blindly retried — reconciliation required first
- Buy timeout returns `UNKNOWN` status, not retry

### 4. ✅ Hard Risk Limits (Correction #4)
Risk engine enforces **atomic** checks before every order:
- **Circuit breaker**: Persistent, survives restarts, has cooldown period
- **Daily loss limit**: Includes realized + unrealized PnL + reserved exposure
- **Max open contracts**: Hard cap on concurrent positions
- **Max stake per contract**: Individual order size limit
- **Max total exposure**: Sum of all open + pending stakes
- **Exposure reservation**: Reserved before submission, released on failure
- **Dashboard override**: Cannot silently bypass safety — explicit reset required

### 5. ✅ Broker Execution Validation (Correction #5)
- Pre-trade proposal validation before buying
- Supported contract discovery
- Error handling for all Deriv API error types
- Graceful handling of `ContractNotFound`, insufficient balance, etc.

### 6. ✅ Restart & Reconnect Recovery (Correction #6)
- Full reconciliation after every reconnect:
  - Restores all subscriptions (ticks, balance, open contracts)
  - Resolves UNKNOWN orders by checking broker state
  - Rebuilds risk state from persistent records
- **Trading is disabled until reconciliation completes**
- Stale data detection blocks entries on unreliable feeds

### 7. ✅ Separated API from Trading Workers (Correction #7)
- FastAPI serves only the dashboard API and WebSocket broadcast
- Trading engine runs independently with its own event loop
- Single execution owner per account
- Dashboard disconnection does not affect trading

### 8. ✅ Security (Correction #8)
- Fernet encryption for broker API tokens at rest
- Pydantic settings with required environment variables
- CORS configuration for frontend isolation
- Broker tokens **never** sent to the browser
- Demo mode is default, live trading requires explicit opt-in
- Audit log tracks all operator actions

### 9. ✅ Persistent Data Records (Correction #9)
Complete database schema for:
- Users with authentication
- Broker accounts with encrypted tokens
- Orders with full lifecycle tracking
- Contracts with settlement records
- Risk events (circuit breaker, exposure limits)
- Daily trading state (persistent circuit breaker)
- Grid configuration
- Audit log (all operator actions)
- Tick data for stale-feed detection

### 10. ✅ Testing Requirements (Correction #10)
The architecture supports testing for:
- Duplicate events (correlation_id deduplication)
- Delayed settlements (UNKNOWN state handling)
- Dropped connections during submission (reconciliation)
- Worker crashes (persistent state recovery)
- Expired credentials (re-authentication flow)

---

## Technology Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Frontend | Next.js 14 (App Router, TypeScript) | Dashboard UI |
| Styling | Tailwind CSS | Dark-mode responsive design |
| Backend | FastAPI (Python) | Async API server |
| Concurrency | Python asyncio + websockets | Non-blocking tick processing |
| Broker | Deriv WebSocket API | Real-time quotes, orders, portfolio |
| Database | PostgreSQL + SQLAlchemy (async) | Persistent execution state |
| Encryption | cryptography.fernet | Broker token security |
| Real-time | WebSocket | Dashboard telemetry stream |

---

## Project Structure

```
deriv-grid-bot/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── main.py              # FastAPI application
│   │   ├── core/
│   │   │   └── config.py            # Settings and configuration
│   │   ├── db/
│   │   │   └── init_db.py           # Database initialization
│   │   ├── models/
│   │   │   └── models.py            # SQLAlchemy models (complete schema)
│   │   ├── trading/
│   │   │   ├── broker.py            # Deriv WebSocket client
│   │   │   ├── engine.py            # Trading orchestrator
│   │   │   ├── risk.py              # Risk engine & circuit breaker
│   │   │   └── strategy.py          # Grid strategy implementation
│   │   └── websocket/               # WebSocket handlers
│   ├── tests/                        # Test directory
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── app/
│   │   ├── layout.tsx               # Next.js layout
│   │   ├── page.tsx                 # Dashboard page
│   │   └── globals.css              # Global styles
│   ├── package.json
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   └── .env.example
└── README.md
```

---

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- PostgreSQL 15+
- Redis (optional, for future distributed locks)

### 1. Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env

# Edit .env with your values:
# - DATABASE_URL (PostgreSQL connection)
# - SECRET_KEY (generate a strong random key)
# - FERNET_KEY (python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
# - Risk parameters (adjust to your demo account size)

# Initialize database
python -m app.db.init_db

# Start the backend
uvicorn app.api.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Copy environment template
cp .env.example .env.local

# Edit .env.local with your backend URLs

# Start the development server
npm run dev
```

### 3. Get a Deriv Demo API Token

1. Go to [Deriv](https://deriv.com) and create a free account
2. Create a **demo** account (virtual money)
3. Go to Settings → API Token
4. Create a new token with **Read** and **Trade** scopes
5. Copy the token — you'll paste it into the dashboard to start the bot

---

## How the Grid Strategy Works

```
                    PUT Levels (price above anchor)
                    ┌─────────────────────────────────────┐
    Level +10  ──── │  Price crosses above → Buy PUT      │
    Level +9   ──── │  Price crosses above → Buy PUT      │
    ...             │                                     │
    Level +1   ──── │  Price crosses above → Buy PUT      │
                    ├─────────────────────────────────────┤
    ANCHOR     ──── │  ◉ Current grid center              │
                    ├─────────────────────────────────────┤
    Level -1   ──── │  Price crosses below → Buy CALL     │
    ...             │                                     │
    Level -9   ──── │  Price crosses below → Buy CALL     │
    Level -10  ──── │  Price crosses below → Buy CALL     │
                    └─────────────────────────────────────┘
                    CALL Levels (price below anchor)
```

- **CALL** contracts: Profit if price is higher at expiry
- **PUT** contracts: Profit if price is lower at expiry
- **Grid logic**: In ranging markets, price bounces between levels → alternating CALLs and PUTs profit
- **Risk**: In trending markets, one side accumulates losses → circuit breaker trips

---

## Risk Management Flow

```
Strategy Signal
      │
      ▼
┌─────────────┐    No   ┌──────────────┐
│ Circuit     │────────→│ REJECTED     │
│ Breaker OK? │         │ (logged)     │
└──────┬──────┘         └──────────────┘
       │ Yes
       ▼
┌─────────────┐    No   ┌──────────────┐
│ Daily Loss  │────────→│ REJECTED     │
│ Limit OK?   │         │ (logged)     │
└──────┬──────┘         └──────────────┘
       │ Yes
       ▼
┌─────────────┐    No   ┌──────────────┐
│ Max Open    │────────→│ REJECTED     │
│ Positions?  │         │ (logged)     │
└──────┬──────┘         └──────────────┘
       │ Yes
       ▼
┌─────────────┐    No   ┌──────────────┐
│ Exposure    │────────→│ REJECTED     │
│ Limit OK?   │         │ (logged)     │
└──────┬──────┘         └──────────────┘
       │ Yes
       ▼
┌─────────────┐
│ RESERVE     │ ← Exposure reserved atomically
│ EXPOSURE    │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ SUBMIT TO   │
│ DERIV API   │
└──────┬──────┘
       │
       ├──→ CONFIRMED: Contract opened, track settlement
       ├──→ REJECTED: Release reservation, log error
       └──→ UNKNOWN: Do NOT retry. Reconcile first.
```

---

## Dashboard Features

- **Real-time connection status** (WebSocket indicator)
- **Bot controls**: Start, Stop, Pause/Resume trading
- **Live metrics**: Balance, PnL, Open contracts, Win rate
- **Risk panel**: Exposure bar, daily loss bar, circuit breaker status
- **Grid status**: Anchor price, current price, trigger count, win rate
- **Circuit breaker reset**: Explicit action with confirmation

---

## Safety Features

| Feature | Description |
|---------|-------------|
| Demo-only default | Live trading disabled by default |
| Circuit breaker | Trips on daily loss limit, requires manual reset |
| Exposure reservation | Atomic check-and-reserve before every order |
| Stale data detection | Blocks entries if tick feed is delayed |
| Reconciliation required | Must complete before trading after reconnect |
| Unknown state handling | Never blindly retries uncertain submissions |
| Audit log | All operator actions are recorded |
| Token encryption | Broker tokens encrypted at rest with Fernet |
| Separate processes | API server ≠ trading worker (no accidental duplication) |

---

## Deployment Notes

- **Backend**: Requires a persistent container (Railway, Render, Fly.io, or VPS). Must maintain WebSocket connections continuously.
- **Frontend**: Can be deployed as a static site on Vercel, Netlify, etc.
- **Database**: Use a managed PostgreSQL instance.
- **Never deploy with `DEBUG=true`** or default secret keys.

---

## MVP Scope (What's Built)

✅ Single account (demo)  
✅ Single symbol (R_100 Volatility Index)  
✅ Single strategy (Grid with CALL/PUT)  
✅ Persistent order state and deduplication  
✅ Risk engine with hard limits  
✅ Circuit breaker with persistent state  
✅ Reconciliation after reconnect  
✅ WebSocket dashboard with real-time updates  
✅ Audit logging  

## Not Yet Built (Future Work)

- Multi-account support
- Additional strategies (Trend Following, Mean Reversion, DCA, Breakout)
- Backtesting framework
- TradingView chart integration (component scaffolded but not connected)
- Alert system (email/Telegram notifications)
- Multi-broker abstraction layer
- Live trading mode (after extensive demo validation)
- Regulatory compliance review

---

## License

This project is for educational and research purposes only.
