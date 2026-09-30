"""Local, authenticated, read-only MT5 bridge. Never substitutes simulated data."""
import hmac
import json
import os
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def iso(seconds):
    return datetime.fromtimestamp(float(seconds), timezone.utc).isoformat()


def market(mt5, symbol, broker_symbol, timeframe):
    if not re.fullmatch(r"[A-Z]{6}", symbol) or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", broker_symbol):
        raise ValueError("Invalid symbol")
    if timeframe not in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"):
        raise ValueError("Invalid timeframe")
    terminal = mt5.terminal_info()
    account = mt5.account_info()
    if terminal is None or not terminal.connected or account is None:
        raise ConnectionError("MT5 is disconnected. Sign into your broker terminal and restart the bridge.")
    expected = os.getenv("MT5_LOGIN")
    if expected and int(expected) != account.login:
        raise ConnectionError("Terminal account differs from configured MT5_LOGIN.")
    if not mt5.symbol_select(broker_symbol, True):
        raise ValueError("Symbol unavailable. Enter its exact name from MT5 Market Watch.")
    spec = mt5.symbol_info(broker_symbol)
    tick = mt5.symbol_info_tick(broker_symbol)
    rates = mt5.copy_rates_from_pos(broker_symbol, getattr(mt5, "TIMEFRAME_" + timeframe), 0, 120)
    if spec is None or tick is None or tick.bid <= 0 or tick.ask < tick.bid or rates is None or len(rates) == 0:
        raise ConnectionError("No broker quote/history available. Open the symbol chart in MT5 and retry.")
    return {
        "provider": "mt5", "symbol": symbol, "brokerSymbol": broker_symbol, "timeframe": timeframe,
        "digits": spec.digits, "bid": tick.bid, "ask": tick.ask,
        "timestamp": iso(tick.time_msc / 1000 if tick.time_msc else tick.time),
        "stale": True, "tradeable": spec.trade_mode != mt5.SYMBOL_TRADE_MODE_DISABLED,
        "account": {"broker": account.company, "account": str(account.login), "currency": account.currency,
                    "balance": account.balance, "equity": account.equity,
                    "mode": {0: "demo", 1: "contest", 2: "live"}.get(account.trade_mode, "unknown")},
        "candles": [{"timestamp": iso(r["time"]), "open": float(r["open"]), "high": float(r["high"]),
                     "low": float(r["low"]), "close": float(r["close"]), "volume": int(r["tick_volume"])} for r in rates],
    }


def handler_for(mt5, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass  # Never log account credentials or request headers.

        def do_GET(self):
            if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + token):
                self.reply(401, {"error": "Unauthorized"})
                return
            query = urlsplit(self.path)
            if query.path != "/market":
                self.reply(404, {"error": "Not found"})
                return
            params = parse_qs(query.query)
            try:
                symbol = params.get("symbol", ["EURUSD"])[0]
                data = market(mt5, symbol, params.get("brokerSymbol", [symbol])[0], params.get("timeframe", ["M5"])[0])
                self.reply(200, data)
            except (ValueError, ConnectionError) as exc:
                self.reply(503, {"error": str(exc)})
            except Exception:
                self.reply(503, {"error": "MT5 bridge unavailable"})

        def reply(self, status, data):
            payload = json.dumps(data, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
    return Handler


def main():
    from dotenv import load_dotenv
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env.local")
    load_dotenv(root / ".env")
    token = os.getenv("MT5_BRIDGE_TOKEN", "")
    if len(token) < 32:
        raise SystemExit("Set MT5_BRIDGE_TOKEN to a random value of at least 32 characters in .env.local.")
    import MetaTrader5 as mt5
    options = {"timeout": 10000}
    if os.getenv("MT5_LOGIN"):
        options["login"] = int(os.environ["MT5_LOGIN"])
    for key in ("password", "server"):
        if os.getenv("MT5_" + key.upper()):
            options[key] = os.environ["MT5_" + key.upper()]
    path = os.getenv("MT5_TERMINAL_PATH")
    success = mt5.initialize(path, **options) if path else mt5.initialize(**options)
    if not success:
        raise SystemExit("MT5 initialization failed. Check terminal path, broker login and server locally.")
    try:
        print("Read-only MT5 bridge listening on http://127.0.0.1:5051", flush=True)
        HTTPServer(("127.0.0.1", 5051), handler_for(mt5, token)).serve_forever()
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
