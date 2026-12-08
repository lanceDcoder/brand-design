# Project summary

## Current trading scope

- One market: Deriv Boom 1000 Index (`BOOM1000`).
- One product: multipliers (`MULTUP` and `MULTDOWN`).
- One strategy: a confirmed breakout using completed 15m bars with 1h/4h EMA 9/21 trend filters.
- Tick stream: live ticks form bars; signals are evaluated only after a bar closes.
- Configured ceiling of 1,001 open positions, subject to lower daily-loss and total-exposure limits.
- Demo accounts only. The dashboard and API are designed for local use.

Other currency pairs, volatility indices, and strategy selectors have been removed from the active trading path. Historical records remain in the database for reconciliation and audit history.

## Strategy behavior

The strategy checks the prior 20 completed 15-minute bars for support and resistance, applies an ATR-based breakout buffer, then requires two consecutive closes beyond the same boundary and aligned EMA 9/21 direction on the 15m, 1h, and 4h timeframes. It rearms a direction only after price returns through the breakout level.

Defaults: $1 stake, 100x multiplier (the lowest value accepted by the checked Deriv demo account), $0.50 stop loss, $1.00 take profit, a $100 daily-loss cap, and a $500 total-exposure cap. The configured open-position ceiling is 1,001, but the loss/exposure checks can block entries earlier. These rules have not been statistically backtested on Boom 1000 in this environment and are not a profitability guarantee. The attached plan was for XAUUSD/GBPJPY; its market-specific results do not establish results for Boom 1000.

## Local services

Docker is not required. Start the backend from `backend` on `127.0.0.1:8001` and the Next.js frontend from `frontend` on `127.0.0.1:3000`. Configure credentials and the database URL in the private `backend/.env` file. Supabase is supported through `DATABASE_URL`.

## Safety and execution

Before entry, the engine checks Deriv demo authentication, reconciles contracts, validates both BOOM1000 multiplier directions, requests both proposals, and passes each signal through daily-loss, stake, and exposure guards. Stop loss and take profit are sent to Deriv as multiplier limit orders. An ambiguous buy blocks further entries until resolved. The app does not claim exact exit prices or guaranteed profit.
