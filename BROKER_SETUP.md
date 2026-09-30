# Real broker prices

The home page now opens the live market terminal. `/simulation` contains the original synthetic bot dashboard. Live quotes never fall back to generated prices. The live terminal does not require PostgreSQL; the simulation workspace still does.

## Windows / MT5

1. Install your broker's MT5 desktop terminal and sign in. Any broker offering a compatible MT5 account can use this bridge; MT4 accounts cannot.
2. Create a Python environment and install dependencies:

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install MetaTrader5 python-dotenv
   ```

3. Create `.env.local` in the project root. Set a random bridge token of at least 32 characters and, if needed, your terminal path:

   ```dotenv
   MT5_BRIDGE_TOKEN=replace-with-a-long-random-private-token
   MT5_TERMINAL_PATH=C:/Program Files/MetaTrader 5/terminal64.exe
   ```

   Generate a token locally with `node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"`. Optional `MT5_LOGIN`, `MT5_PASSWORD`, and `MT5_SERVER` select a particular account. Otherwise the signed-in terminal account is used. The bridge verifies a configured login on each request.

4. Start the read-only bridge:

   ```powershell
   .\.venv\Scripts\python.exe scripts/mt5_bridge.py
   ```

5. In another terminal run `npm install`, then `npm run dev -- --hostname 127.0.0.1`. Open http://127.0.0.1:3000 and select MT5. Enter the exact Market Watch symbol (including suffixes such as EURUSDm), then connect.

Keep MT5 and the bridge running. After changing credentials, restart the bridge and Next.js. Changing the terminal account while connected changes the displayed account unless MT5_LOGIN pins it. Disconnect in the UI stops polling, not the desktop terminal.

## OANDA v20

Set `OANDA_API_TOKEN`, `OANDA_ACCOUNT_ID`, and `OANDA_ENVIRONMENT=practice` or `live` in `.env.local`. Restart Next.js and choose OANDA. API access depends on the account and region. Credentials stay on the server. No Python bridge is needed.

## Behavior and limits

- Real bid/ask quotes and 120 historical candles are requested every two seconds after the previous request finishes. This is polling, not an exchange tick stream.
- Broker timestamps older than 30 seconds are marked stale, including closed markets. Errors remove the displayed quote and chart instead of presenting cached prices as live.
- MT5 candles are bid candles with tick volume. OANDA candles use midpoint prices.
- The current view links one account at a time and is read-only. It does not submit orders, connect the legacy bots to a real account, or reconcile legacy simulated trades with broker positions.
- The API is intended for local use. Bind Next.js to 127.0.0.1. Do not deploy account endpoints publicly without authentication.
- Other brokers need a provider adapter in `src/lib/forex/live.ts` that returns `LiveMarket`. An arbitrary broker URL is not sufficient: authentication, symbols and market-data contracts differ.

Official interfaces: [MT5 initialize](https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py), [MT5 candles](https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesfrompos_py), [OANDA pricing](https://developer.oanda.com/rest-live-v20/pricing-ep/).
