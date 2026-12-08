"""Single-market Boom 1000 breakout strategy built from live tick bars."""
from collections import deque
from datetime import datetime, timezone
from app.core.config import settings
import math
from typing import Deque, Dict, Iterable, List, Optional

BOOM_SYMBOL = "BOOM1000"
BOOM_STRATEGY_KEY = "boom1000_breakout"
BOOM_STRATEGY_NAME = "Boom 1000 Confirmed Breakout"
TIMEFRAME_SECONDS = {"15m": 900, "1h": 3600, "4h": 14400}

# The dashboard and API expose one fixed market and one fixed strategy.
STRATEGY_CATALOG = [{
    "key": BOOM_STRATEGY_KEY,
    "name": BOOM_STRATEGY_NAME,
    "description": (
        "Confirmed 15-minute support/resistance breakout with EMA 9/21 alignment "
        "on 15-minute, 1-hour, and 4-hour bars."
    ),
}]


def is_supported_strategy(strategy_key: str) -> bool:
    return strategy_key == BOOM_STRATEGY_KEY


def get_strategy_name(strategy_key: str = BOOM_STRATEGY_KEY) -> str:
    return BOOM_STRATEGY_NAME if is_supported_strategy(strategy_key) else "Unknown strategy"


def _clean_bar(bar: Dict) -> Optional[Dict]:
    try:
        clean = {
            "epoch": int(float(bar["epoch"])),
            "open": float(bar["open"]),
            "high": float(bar["high"]),
            "low": float(bar["low"]),
            "close": float(bar["close"]),
        }
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    values = (clean["open"], clean["high"], clean["low"], clean["close"])
    if (
        clean["epoch"] < 0
        or not all(math.isfinite(value) for value in values)
        or min(values) <= 0
        or clean["high"] < max(clean["open"], clean["close"])
        or clean["low"] > min(clean["open"], clean["close"])
    ):
        return None
    return clean


class Boom1000BreakoutStrategy:
    """A single-entry-per-breakout strategy for Boom 1000 multipliers.

    Historical bars only warm the indicators. Live 15-minute bars trigger an
    entry after two consecutive closes beyond the same prior range boundary.
    Trend confirmation uses EMA 9/21 on the entry and both higher timeframes.
    """

    def __init__(
        self,
        symbol: str = BOOM_SYMBOL,
        stake: float = 1.0,
        multiplier: float = 1.0,
        stop_loss: float = 0.50,
        take_profit: float = 1.00,
        lookback_bars: int = 20,
        atr_buffer: float = 0.10,
    ):
        if symbol != BOOM_SYMBOL:
            raise ValueError("This strategy is restricted to BOOM1000")
        self.symbol = BOOM_SYMBOL
        self.strategy_key = BOOM_STRATEGY_KEY
        self.strategy_name = BOOM_STRATEGY_NAME
        self.stake = float(stake)
        self.multiplier = float(multiplier)
        self.stop_loss = float(stop_loss)
        self.take_profit = float(take_profit)
        self.lookback_bars = max(5, int(lookback_bars))
        self.atr_buffer = max(0.0, float(atr_buffer))
        self._bars: Dict[str, Deque[Dict]] = {
            timeframe: deque(maxlen=1200) for timeframe in TIMEFRAME_SECONDS
        }
        self._armed_up = True
        self._armed_down = True
        self._last_up_level: Optional[float] = None
        self._last_down_level: Optional[float] = None
        self._current_price: Optional[float] = None
        self._last_signal_reason: Optional[str] = None
        self.total_signals = 0
        self.wins = 0
        self.losses = 0
        self._signal_counter = 0

    @staticmethod
    def _ema(values: List[float], period: int) -> Optional[float]:
        if len(values) < period:
            return None
        alpha = 2.0 / (period + 1.0)
        result = sum(values[:period]) / period
        for value in values[period:]:
            result = alpha * value + (1.0 - alpha) * result
        return result

    @staticmethod
    def _atr(bars: Iterable[Dict], period: int = 14) -> Optional[float]:
        rows = list(bars)
        if len(rows) < period + 1:
            return None
        ranges = []
        for index in range(1, len(rows)):
            bar, previous = rows[index], rows[index - 1]
            ranges.append(max(
                bar["high"] - bar["low"],
                abs(bar["high"] - previous["close"]),
                abs(bar["low"] - previous["close"]),
            ))
        result = sum(ranges[-period:]) / period
        return result if result > 0 and math.isfinite(result) else None

    def seed_bars(self, timeframe: str, bars: Iterable[Dict]) -> None:
        if timeframe not in self._bars:
            raise ValueError("Unsupported Boom 1000 timeframe")
        latest = self._bars[timeframe][-1]["epoch"] if self._bars[timeframe] else -1
        for raw in bars:
            bar = _clean_bar(raw)
            if bar is None or bar["epoch"] <= latest:
                continue
            self._bars[timeframe].append(bar)
            latest = bar["epoch"]
        if timeframe == "15m" and self._bars[timeframe]:
            self._current_price = self._bars[timeframe][-1]["close"]

    def on_completed_bar(self, timeframe: str, raw_bar: Dict) -> Optional[Dict]:
        if timeframe not in self._bars:
            return None
        bar = _clean_bar(raw_bar)
        if bar is None:
            return None
        history = self._bars[timeframe]
        if history and bar["epoch"] <= history[-1]["epoch"]:
            return None
        history.append(bar)
        if timeframe != "15m":
            return None

        self._current_price = bar["close"]
        bars = list(history)
        if len(bars) < self.lookback_bars + 2:
            return None

        # The two latest bars are the breakout and confirmation bars. The
        # range is calculated only from bars that existed before the breakout.
        breakout, confirmation = bars[-2], bars[-1]
        range_bars = bars[-self.lookback_bars - 2:-2]
        if len(range_bars) != self.lookback_bars:
            return None
        resistance = max(item["high"] for item in range_bars)
        support = min(item["low"] for item in range_bars)
        atr = self._atr(bars[-18:-2], 14)
        if atr is None:
            return None
        buffer = atr * self.atr_buffer

        if self._last_up_level is not None and confirmation["close"] <= self._last_up_level:
            self._armed_up = True
            self._last_up_level = None
        if self._last_down_level is not None and confirmation["close"] >= self._last_down_level:
            self._armed_down = True
            self._last_down_level = None

        closes_15m = [item["close"] for item in bars]
        closes_1h = [item["close"] for item in self._bars["1h"]]
        closes_4h = [item["close"] for item in self._bars["4h"]]
        ema15_fast, ema15_slow = self._ema(closes_15m, 9), self._ema(closes_15m, 21)
        ema1h_fast, ema1h_slow = self._ema(closes_1h, 9), self._ema(closes_1h, 21)
        ema4h_fast, ema4h_slow = self._ema(closes_4h, 9), self._ema(closes_4h, 21)
        if None in (ema15_fast, ema15_slow, ema1h_fast, ema1h_slow, ema4h_fast, ema4h_slow):
            return None

        bullish_bias = (
            ema15_fast > ema15_slow
            and ema1h_fast > ema1h_slow
            and ema4h_fast > ema4h_slow
        )
        bearish_bias = (
            ema15_fast < ema15_slow
            and ema1h_fast < ema1h_slow
            and ema4h_fast < ema4h_slow
        )
        bullish_breakout = (
            breakout["close"] > resistance + buffer
            and confirmation["close"] > resistance + buffer
            and confirmation["low"] >= resistance - (0.25 * atr)
        )
        bearish_breakout = (
            breakout["close"] < support - buffer
            and confirmation["close"] < support - buffer
            and confirmation["high"] <= support + (0.25 * atr)
        )

        direction = None
        reason = None
        if bullish_breakout and bullish_bias and self._armed_up:
            direction = "MULTUP"
            reason = "Two 15-minute closes confirmed a resistance break; EMA 9/21 bias is bullish on 15m, 1h, and 4h"
            self._armed_up = False
            self._last_up_level = resistance
        elif bearish_breakout and bearish_bias and self._armed_down:
            direction = "MULTDOWN"
            reason = "Two 15-minute closes confirmed a support break; EMA 9/21 bias is bearish on 15m, 1h, and 4h"
            self._armed_down = False
            self._last_down_level = support
        if not direction:
            return None

        self._signal_counter += 1
        self.total_signals += 1
        self._last_signal_reason = reason
        return {
            "signal_id": f"{self.strategy_key}-{self.symbol}-{bar['epoch']}-{self._signal_counter}",
            "strategy_key": self.strategy_key,
            "strategy_name": self.strategy_name,
            "reason": reason,
            "symbol": self.symbol,
            "contract_type": direction,
            "stake": self.stake,
            "multiplier": self.multiplier,
            "stop_loss": self.stop_loss,
            "take_profit": self.take_profit,
            "duration": 0,
            "duration_unit": "open",
            "trigger_price": confirmation["close"],
            "current_price": confirmation["close"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def record_outcome(self, _grid_level: Optional[int], won: bool) -> None:
        if won:
            self.wins += 1
        else:
            self.losses += 1

    def get_status(self) -> Dict:
        settled = self.wins + self.losses
        fast = {frame: self._ema([bar["close"] for bar in bars], 9) for frame, bars in self._bars.items()}
        slow = {frame: self._ema([bar["close"] for bar in bars], 21) for frame, bars in self._bars.items()}
        return {
            "strategy_key": self.strategy_key,
            "strategy_name": self.strategy_name,
            "symbol": self.symbol,
            "current_price": self._current_price,
            "bars_seen": {frame: len(bars) for frame, bars in self._bars.items()},
            "warmup_bars": {"15m": self.lookback_bars + 2, "1h": 21, "4h": 21},
            "ema_fast": fast,
            "ema_slow": slow,
            "multiplier": self.multiplier,
            "stake": self.stake,
            "stop_loss": self.stop_loss,
            "take_profit": self.take_profit,
            "max_open_positions": settings.MAX_OPEN_CONTRACTS,
            "input_basis": "live ticks aggregated to completed 15m, 1h, and 4h bars",
            "total_signals": self.total_signals,
            "last_signal_reason": self._last_signal_reason,
            "wins": self.wins,
            "losses": self.losses,
            "win_rate": self.wins / settled * 100 if settled else 0,
        }
