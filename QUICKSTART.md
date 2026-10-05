# Deriv Grid Bot - Quick Start Guide

## What This Is

An automated grid trading bot for Deriv demo accounts. It trades synthetic indices (like Volatility 100) using CALL/PUT contracts with a grid strategy.

**⚠️ DEMO ACCOUNTS ONLY** - Never use real money until you've thoroughly tested and understand the risks.

---

## Fast Start (Docker)

```bash
# Clone or download the project
cd deriv-grid-bot

# Start everything with Docker
docker-compose up --build

# Access the dashboard
open http://localhost:3000
```

---

## Manual Start

### Backend

```bash
cd backend

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your database URL and secret keys

# Generate a Fernet key for token encryption:
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Initialize database (requires PostgreSQL running)
python3 -m app.db.init_db

# Start the server
uvicorn app.api.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend

```bash
cd frontend

# Install dependencies
npm install

# Configure environment
cp .env.example .env.local
# Edit .env.local with your backend URLs

# Start development server
npm run dev
```

---

## Get Your Deriv Demo API Token

1. **Create a Deriv Account**
   - Go to [deriv.com](https://deriv.com)
   - Sign up for a free account

2. **Create a Demo Account**
   - After login, switch to a **Demo** account (virtual money)
   - You'll get $10,000 in virtual funds

3. **Generate API Token**
   - Go to Settings → API Token
   - Click "Create Token"
   - Name it something like "Grid Bot Demo"
   - Select scopes: **Read** and **Trade**
   - Copy the token (you'll paste it into the dashboard)

---

## Using the Dashboard

1. **Open the Dashboard**
   - Navigate to http://localhost:3000
   - You'll see the trading control panel

2. **Start the Bot**
   - Paste your Deriv API token
   - Click "Start Bot"
   - The bot will connect to Deriv and begin streaming prices

3. **Enable Trading**
   - Click "Resume Trading" to start executing grid signals
   - Watch the metrics update in real-time

4. **Monitor Activity**
   - **Balance**: Your demo account balance
   - **Daily PnL**: Today's profit/loss
   - **Open Contracts**: Active positions
   - **Win Rate**: Percentage of winning trades
   - **Exposure**: Total stake at risk

5. **Safety Controls**
   - **Pause Trading**: Stop new trades without disconnecting
   - **Stop Bot**: Fully disconnect from Deriv
   - **Reset Breaker**: Manual reset if circuit breaker trips

---

## How It Works

### Grid Strategy

```
Price moves down through grid levels → Buy CALL (expect bounce up)
Price moves up through grid levels   → Buy PUT (expect bounce down)
```

Each contract has a fixed duration (5 ticks by default). If price moves in the predicted direction by expiry, the contract wins. If not, it loses.

### Risk Protection

- **Daily Loss Limit**: Stops trading after losing $100 (configurable)
- **Max Open Contracts**: Never more than 10 simultaneous positions
- **Max Exposure**: Total stake at risk capped at $500
- **Circuit Breaker**: Trips automatically on limit breach, requires manual reset
- **Stale Data Detection**: Won't trade if price feed is delayed

### Order Lifecycle

```
Signal Generated → Risk Check → Submit to Deriv → Track Settlement
                                              ↓
                                    CONFIRMED / REJECTED / UNKNOWN
```

**UNKNOWN** orders (network timeout, etc.) are never retried blindly. The bot reconciles with the broker first.

---

## Configuration

Edit `backend/.env` to customize:

| Setting | Default | Description |
|---------|---------|-------------|
| `GRID_SYMBOL` | R_100 | Trading symbol |
| `GRID_LEVELS_PER_SIDE` | 10 | Number of grid levels above/below anchor |
| `GRID_SPACING_PIPS` | 5.0 | Distance between levels (in pips) |
| `GRID_CONTRACT_DURATION` | 5 | Contract duration in ticks |
| `GRID_DEFAULT_STAKE` | 1.0 | Stake per contract (USD) |
| `MAX_DAILY_LOSS_USD` | 100.0 | Daily loss limit before circuit breaker |
| `MAX_OPEN_CONTRACTS` | 10 | Maximum simultaneous positions |
| `MAX_TOTAL_EXPOSURE_USD` | 500.0 | Maximum total stake at risk |

---

## Troubleshooting

### "ContractNotFound" Error
- The contract may have already expired or been sold
- Check your open contracts on Deriv dashboard
- The bot tracks all contracts and handles this gracefully

### "Circuit Breaker Tripped"
- You've hit the daily loss limit
- Review your trades in the dashboard
- Click "Reset Breaker" to resume (only if you understand why it tripped)

### "Stale Data Detected"
- Your internet connection or Deriv's feed is slow
- The bot pauses trading until fresh data arrives
- This is a safety feature, not an error

### Bot Won't Start
- Check that PostgreSQL is running
- Verify your `.env` file has valid database credentials
- Ensure your Deriv API token has **Trade** scope

---

## Safety Checklist

Before enabling trading:

- [ ] Using a **demo** account (not real money)
- [ ] Understand how grid trading works
- [ ] Know the risks (trending markets can cause losses)
- [ ] Set appropriate risk limits for your demo balance
- [ ] Tested in a simulated environment
- [ ] Have a plan for what to do if the circuit breaker trips

---

## Next Steps

- **Add More Symbols**: Edit `GRID_SYMBOL` in `.env`
- **Adjust Strategy**: Modify grid parameters (levels, spacing, duration)
- **Backtest**: Add historical data testing (future feature)
- **Alerts**: Set up notifications for circuit breaker trips (future feature)

---

## Support

- **Deriv API Documentation**: https://developers.deriv.com
- **Deriv Demo Accounts**: https://deriv.com/demo
- **Project Issues**: Check the README for architecture details

---

## ⚠️ Remember

**This is for demo accounts and educational purposes only.** Trading involves substantial risk of loss. Past performance does not guarantee future results. Always test thoroughly before considering any real-money deployment.
