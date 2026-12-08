# Quick start: Boom 1000 demo bot

This setup runs locally on Windows with PowerShell. Docker is not needed.

## 1. Configure the backend

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` with the required private configuration. Use your Supabase database URL if that is the database configured for this project. Set the Deriv app ID, `SECRET_KEY`, and `FERNET_KEY`. Generate the Fernet value with:

```powershell
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep `backend/.env` private.

Start the API from the `backend` folder:

```powershell
$env:DEBUG = "false"
.\.venv\Scripts\python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8001
```

## 2. Start the frontend

Open another PowerShell window:

```powershell
cd frontend
npm install
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Visit `http://127.0.0.1:3000`.

## 3. Connect a demo account

Enter the Deriv demo account ID and a demo API token with trade permission. The bot is restricted to Boom 1000 (`BOOM1000`), multiplier contracts (`MULTUP` / `MULTDOWN`), and the confirmed-breakout strategy. Live ticks are aggregated into closed 15-minute, 1-hour, and 4-hour bars.

If an earlier demo activation is still enabled in the database, the API resumes it on startup. Pause it first if you do not want trading to resume.

Default settings are a $1 stake, 100x multiplier (the lowest value accepted by the checked Deriv demo account), $0.50 stop loss, $1.00 take profit, a 1,001 concurrent-position ceiling, a $100 daily-loss limit, and a $500 total-exposure limit. Exposure limits can block entries earlier. Strategy profitability has not been established. Use demo only and verify account activity in Deriv.

If startup reports an uncertain order, check Deriv account history and use the dashboard recovery controls before resuming.
