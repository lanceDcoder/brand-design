"""Read-only broker research. Never submits proposals, buys, or sells.

Run from the repository root. Saved candles make the report reproducible.
Historical windows do not substitute for later forward observations.
"""
import argparse
import json
import math
import sys
import time
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtest import Backtester
from config import Config, load_config
from deriv_client import DerivClient
from market_data import Candle, parse_candles
from run_local import configure_demo_account
from strategy import strategy_for_market

SYMBOLS = ("R_10", "R_25", "R_50", "R_75", "R_100", "stpRNG")
PAYOUT = 1.75  # assumption: 75 cents net per winning $1 contract


def lower_bound(wins, count):
    if count == 0:
        return 0.0
    p, z = wins / count, 1.96
    return (p + z*z/(2*count) - z*math.sqrt(p*(1-p)/count + z*z/(4*count*count))) / (1+z*z/count)


def metrics(result):
    return dict(trades=result.n, wins=result.wins, win_rate=result.win_rate,
                net_profit=round(result.net_profit, 2),
                max_drawdown=round(result.max_drawdown, 2),
                max_losing_streak=result.longest_losing_streak,
                win_rate_lower_95=lower_bound(result.wins, result.n))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data/selective-pullback-20261123")
    parser.add_argument("--cached", action="store_true")
    parser.add_argument("--legacy-cache", help="Use existing candles-SYMBOL.json snapshots without network access")
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    cfg = Config(app_id="research", api_token="", deriv_strategy_mode="selective_pullback",
                 max_open_contracts=1, duration=3, ai_brain_enabled=False,
                 loss_cooldown_minutes=0)
    client = None
    if not args.cached and not args.legacy_cache:
        configure_demo_account()
        client = DerivClient(load_config())
        try:
            client.connect()
        except Exception:
            client.close()
            raise RuntimeError("Broker connection unavailable; use --cached or --legacy-cache for offline research") from None
        if client.account_type != "demo":
            client.close()
            raise RuntimeError("Research requires the demo account")
    rows, errors = [], []
    try:
        for symbol in SYMBOLS:
            target = output / f"{symbol}.json"
            try:
                if args.legacy_cache:
                    source = Path(args.legacy_cache) / f"candles-{symbol}.json"
                    legacy = json.loads(source.read_text())
                    snapshot = {"source": str(source), "candles":
                                {str(gran): legacy[key] for key, gran in (("1m",60),("5m",300),("1h",3600))}}
                    target.write_text(json.dumps(snapshot), encoding="utf-8")
                elif args.cached:
                    snapshot = json.loads(target.read_text())
                else:
                    cutoff = int(time.time())
                    snapshot = {"captured_at": cutoff, "symbol": symbol, "candles": {}}
                    for gran, count in ((60, 1000), (300, 500), (3600, 300)):
                        bars = parse_candles(client.candles(symbol, granularity=gran, count=count))
                        snapshot["candles"][str(gran)] = [asdict(b) for b in bars if b.epoch+gran <= cutoff]
                    target.write_text(json.dumps(snapshot), encoding="utf-8")
                frames = {int(gran): [Candle(**b) for b in bars]
                          for gran, bars in snapshot["candles"].items()}
                bars = frames[60]
                if len(bars) < 500:
                    raise ValueError("Insufficient minute history")
                split = 205 + int((len(bars)-205)*.65)
                row = {"symbol": symbol, "candles_1m": len(bars),
                       "start_epoch": bars[0].epoch, "end_epoch": bars[-1].epoch+60,
                       "holdout_start_epoch": bars[split].epoch,
                       "payout_multiple_assumption": PAYOUT}
                for mode in ("trend", "selective_pullback"):
                    candidate = replace(cfg, deriv_strategy_mode=mode)
                    replay = Backtester(candidate, payout_multiple=PAYOUT,
                                        strategy=strategy_for_market(symbol, candidate))
                    row[mode] = {}
                    for phase, start, end in (("train", 205, split-3), ("holdout", split, len(bars)-3)):
                        result = replay.run(symbol, bars, frames[300], frames[3600],
                                            duration_minutes=3, start_index=start, end_index=end)
                        row[mode][phase] = metrics(result)
                candidate = row["selective_pullback"]
                row["historical_gate_passed"] = (
                    candidate["train"]["trades"] >= 100 and candidate["train"]["net_profit"] > 0
                    and candidate["holdout"]["trades"] >= 50
                    and candidate["holdout"]["net_profit"] > 0
                    and candidate["holdout"]["win_rate_lower_95"] > 1/PAYOUT
                    and candidate["holdout"]["max_drawdown"] <= 5)
                rows.append(row)
                print(json.dumps({"symbol": symbol, **candidate,
                                  "historical_gate_passed": row["historical_gate_passed"]}), flush=True)
            except Exception as exc:
                errors.append({"symbol": symbol, "error_type": type(exc).__name__})
                print(f"{symbol}: research unavailable ({type(exc).__name__})", flush=True)
    finally:
        if client:
            client.close()
    report = {"strategy_id": "selective_pullback_v1", "generated_at": int(time.time()),
              "status": "HOLD_OBSERVATION_ONLY", "automatic_promotion": False,
              "data_source": "existing historical snapshots" if args.legacy_cache or args.cached else "fresh broker download",
              "payout_multiple_assumption": PAYOUT,
              "historical_gate": "Per market: 100 train and 50 holdout trades, positive profit in both, holdout Wilson 95% lower bound above break-even, drawdown <= $5.",
              "forward_gate": "At least 50 later non-overlapping observations per market, positive estimated return, confidence bound above current quoted break-even; manual review required. Historical gate alone never enables purchases.",
              "limitations": ["Fixed payout assumption; no broker fills or slippage simulation.",
                              "Per-market signal replay, not portfolio P/L; aggregate exposure and daily stops are not simulated.",
                              "Forward evidence requires new data after strategy selection; none inferred from this replay.",
                              "Displayed dollar results are hypothetical and exclude account balance reconciliation."],
              "markets": rows, "errors": errors}
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = ["# Selective pullback v1 validation", "", "Status: **HOLD — observation only**.", "",
             "Data source: " + report["data_source"] + ".", "",
             "Fixed 3-minute expiry, $1 stake, assumed 1.75 total payout per winning contract.", "",
             "| Market | Training trades | Training P/L | Holdout trades | Holdout P/L | Historical gate |",
             "|---|---:|---:|---:|---:|---|"]
    for row in rows:
        train, hold = (row["selective_pullback"][phase] for phase in ("train", "holdout"))
        lines.append(f"| {row['symbol']} | {train['trades']} | ${train['net_profit']:.2f} | {hold['trades']} | ${hold['net_profit']:.2f} | {'Pass' if row['historical_gate_passed'] else 'Fail / insufficient evidence'} |")
    lines += ["", report["historical_gate"], "", report["forward_gate"], "", *report["limitations"]]
    lines += ["", "Snapshot periods (UTC):"]
    for row in rows:
        start = datetime.fromtimestamp(row["start_epoch"], timezone.utc).isoformat()
        end = datetime.fromtimestamp(row["end_epoch"], timezone.utc).isoformat()
        lines.append(f"- {row['symbol']}: {start} to {end}")
    if errors:
        lines += ["", "Unavailable markets: " + ", ".join(e["symbol"] for e in errors)]
    (output / "report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
