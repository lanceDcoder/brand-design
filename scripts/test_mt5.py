"""Diagnostic script to test MT5 Adapter connectivity and symbol normalization."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.mt5.adapter import MT5Adapter
from app.mt5.symbols import SymbolRegistry


def main() -> None:
    registry = SymbolRegistry(broker_suffix="m")
    adapter = MT5Adapter(symbol_registry=registry, environment="DEMO")
    adapter.connect()
    acct = adapter.get_account_info()
    tick = adapter.get_tick("EURUSD")
    print(f"MT5 Connected: {acct.connected} | Mode: {'SIMULATION' if adapter.simulation_mode else 'NATIVE'}")
    print(f"Account: {acct.account_number} ({acct.environment}) | Equity: ${acct.equity:,.2f}")
    print(f"EURUSD -> Broker Symbol: {tick.broker_symbol} | Bid: {tick.bid} | Ask: {tick.ask} | Spread: {tick.spread_pips} pips")


if __name__ == "__main__":
    main()
