"""Market Data Service supporting M1..D1 timeframes and stale tick detection."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from app.config import SUPPORTED_TIMEFRAMES
from app.mt5.adapter import MT5Adapter, NormalizedCandle, NormalizedTick
from app.utils.time import ensure_utc, utc_now


class MarketDataService:
    """Provides live prices, spreads, multi-timeframe candles, and staleness checks."""

    def __init__(self, adapter: MT5Adapter, stale_threshold_seconds: int = 30) -> None:
        self.adapter = adapter
        self.stale_threshold_seconds = stale_threshold_seconds

    def get_latest_tick(self, symbol: str) -> NormalizedTick:
        return self.adapter.get_tick(symbol)

    def is_tick_stale(self, tick: NormalizedTick, now: Optional[datetime] = None) -> bool:
        ref = ensure_utc(now or utc_now())
        tick_ts = ensure_utc(tick.timestamp)
        age_seconds = (ref - tick_ts).total_seconds()
        return age_seconds > self.stale_threshold_seconds

    def get_candles(
        self, symbol: str, timeframe: str = "H1", count: int = 100
    ) -> List[NormalizedCandle]:
        tf = timeframe.upper()
        if tf not in SUPPORTED_TIMEFRAMES:
            raise ValueError(
                f"Unsupported timeframe '{timeframe}'. Supported: {SUPPORTED_TIMEFRAMES}"
            )
        return self.adapter.get_candles(symbol, tf, count)
