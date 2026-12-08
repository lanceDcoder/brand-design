# Selective pullback v1

With `SELECTIVE_AUTO_UNLOCK=true`, this strategy automatically qualifies each
market for **demo-only** purchases. It observes until that market has passed
all three fixed chronological phases. A qualifying signal alone never unlocks
trading. With the switch false, the original observation-only block remains.

For each market, the first 100 training and 50 holdout outcomes must have
positive estimated profit. Holdout and the first 50 later forward outcomes
must each have a Wilson 95% lower win-rate bound above break-even and maximum
drawdown no greater than $5. All phases use a conservative assumed 1.75x total
payout. Each actual proposal must still pay at least 1.75x and pass validation.

The scanner seeds training/holdout once from its completed historical candle
window, then fills missing samples through new observations. Historical data
cannot count as forward evidence. Live observations are recorded before a
future whole-minute entry and resolved only after their three-minute expiry;
overlapping samples are excluded. They are hypothetical fills and are not
identical to broker execution. Sampling can take days or longer, and a market
may never qualify. Failed blocks are not replaced by better rolling samples.

Qualification is persisted in SQLite and survives a restart. Strategy/replay
code or relevant configuration changes invalidate it. Approval and forward
evidence expire after seven days. Five or more subsequent settled trades with
nonpositive combined return, or nonpositive return across the latest 20 later
observations, relock that market. Expired/revoked approvals require a new
strategy review; the system does not repeatedly retry failed validation.
The dashboard displays per-market progress and automatic unlock/relock status.

Rules are fixed for this version:

- Exclude Boom/Crash entirely.
- Use only completed, finite, contiguous and fresh candles; require 205 bars
  per timeframe and evaluate at most the latest 260 bars.
- Require 1-hour and 5-minute EMA20/50/200 alignment and EMA20 slope in the
  same direction. EMA20/50 separation must be at least 0.25 ATR on both.
- Require the 1-minute EMA20/50 trend to agree. The preceding candle must
  touch EMA20 within 0.25 ATR without breaking EMA50 by more than 0.25 ATR.
- Require a closed confirmation candle beyond the preceding candle's high
  (CALL) or low (PUT), reclaiming EMA20, with body at least half its range.
- Reject confirmation ranges above 1.8 ATR or entries more than 0.8 ATR
  from EMA20. Require RSI14 45–70 for CALL, 30–55 for PUT.
- Require at least 1 ATR of room to an identified opposing swing level.
- Use a fixed three-minute expiry. The score of 100 means every rule passed;
  it is not a probability of winning. The adaptive brain cannot alter these rules.

Configuration requires demo USD, $1 stake, one open contract, no martingale,
$5 daily loss limit and a three-loss stop requiring manual reset. Prior loss
history is preserved. Existing risk logic blocks a purchase whose stake could
reach the daily loss cap, so it may stop before the full $5 is spent.

Run `backend\.venv\Scripts\python.exe scripts\validate_selective_pullback.py`
for a read-only fresh broker download and chronological 65/35 replay after
warmup. Replay the same files with `--cached`; use `--legacy-cache
data\autonomous-research` for the older saved snapshots. Historical train and
holdout trades cannot cross the split. Payout is explicitly assumed to be
1.75x, not measured from current proposals. Results are per-market hypothetical
signal returns, not account or portfolio P/L.

The standalone report requires, per market, at least 100 training and 50 holdout trades,
positive returns in both, holdout drawdown at most $5, and a Wilson 95% lower
win-rate bound above break-even. Later non-overlapping forward observations
(at least 50 per market) and current payout evidence are also required for
review. It is diagnostic and cannot grant runtime approval; the automatic gate
recomputes evidence from its own versioned records. These thresholds do not
guarantee profitability. Older raw shadow records and earlier JSON reports are
not imported into the gate.

Current proposal fields follow the [Deriv proposal documentation](https://developers.deriv.com/comparison/proposal/).
Keeping the fixed holdout and later observations separate avoids repeatedly
selecting favorable samples, a risk described in [research on backtest overfitting](https://www.davidhbailey.com/dhbpapers/overfitting.pdf).

Account reconciliation remains separate: the earlier difference between
broker balance decline and the local settled-trade total is unresolved.
