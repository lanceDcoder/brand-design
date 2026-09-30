"""Base Strategy interface and quantitative indicator helpers (zero look-ahead)."""
from __future__ import annotations

import math
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from app.config import SignalDirection
from app.mt5.adapter import NormalizedCandle, NormalizedTick
from app.mt5.symbols import SymbolSpec
from app.utils.time import utc_now


@dataclass
class StrategySignal:
    signal_id: str
    direction: SignalDirection
    symbol: str
    timeframe: str
    entry_price: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    reason: str
    confidence: float
    strategy_name: str
    strategy_version: str
    timestamp: datetime = field(default_factory=utc_now)
    suggested_volume_multiplier: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseStrategy(ABC):
    """
    Common Strategy Interface.
    Strategies must NEVER directly send broker orders; they only return a StrategySignal.
    """

    strategy_code: str = "BASE"
    name: str = "Base Strategy"
    version: str = "1.0.0"

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self.config: Dict[str, Any] = {**self.default_config(), **(config or {})}
        self.validate_config()

    @classmethod
    @abstractmethod
    def config_schema(cls) -> Dict[str, Any]:
        """Return JSON-serializable schema describing configurable parameters."""

    @classmethod
    @abstractmethod
    def default_config(cls) -> Dict[str, Any]:
        """Return default parameter dictionary."""

    def validate_config(self) -> None:
        """Validate strategy configuration parameters."""
        schema = self.config_schema()
        for key, spec in schema.get("properties", {}).items():
            if key in self.config:
                val = self.config[key]
                if "minimum" in spec and isinstance(val, (int, float)) and val < spec["minimum"]:
                    raise ValueError(f"Parameter '{key}' ({val}) is below minimum {spec['minimum']}")
                if "maximum" in spec and isinstance(val, (int, float)) and val > spec["maximum"]:
                    raise ValueError(f"Parameter '{key}' ({val}) exceeds maximum {spec['maximum']}")

    @abstractmethod
    def evaluate(
        self,
        candles: List[NormalizedCandle],
        tick: NormalizedTick,
        symbol_spec: SymbolSpec,
        open_positions: Optional[List[Dict[str, Any]]] = None,
        account_equity: float = 100000.0,
    ) -> StrategySignal:
        """Evaluate closed historical candles + current tick to produce a signal without look-ahead."""

    def _make_signal(
        self,
        direction: SignalDirection,
        symbol_spec: SymbolSpec,
        timeframe: str,
        entry_price: float,
        stop_loss: Optional[float],
        take_profit: Optional[float],
        reason: str,
        confidence: float = 0.75,
        multiplier: float = 1.0,
        timestamp: Optional[datetime] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> StrategySignal:
        return StrategySignal(
            signal_id=f"SIG-{uuid.uuid4().hex[:12].upper()}",
            direction=direction,
            symbol=symbol_spec.canonical_symbol,
            timeframe=timeframe,
            entry_price=round(entry_price, symbol_spec.digits),
            stop_loss=round(stop_loss, symbol_spec.digits) if stop_loss is not None else None,
            take_profit=round(take_profit, symbol_spec.digits) if take_profit is not None else None,
            reason=reason,
            confidence=round(max(0.0, min(1.0, confidence)), 2),
            strategy_name=self.name,
            strategy_version=self.version,
            timestamp=timestamp or utc_now(),
            suggested_volume_multiplier=multiplier,
            metadata=metadata or {},
        )


# ============================================================================
# TECHNICAL INDICATORS (PURE FUNCTIONS ON CLOSED CANDLES ONLY)
# ============================================================================

def calc_ema(values: List[float], period: int) -> List[float]:
    if not values or period <= 0:
        return []
    k = 2.0 / (period + 1.0)
    ema = [values[0]]
    for price in values[1:]:
        ema.append(price * k + ema[-1] * (1.0 - k))
    return ema


def calc_rsi(closes: List[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0
    gains = 0.0
    losses = 0.0
    for i in range(-period, 0):
        diff = closes[i] - closes[i - 1]
        if diff > 0:
            gains += diff
        else:
            losses -= diff
    avg_gain = gains / period
    avg_loss = losses / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def calc_bollinger(closes: List[float], period: int = 20, std_dev: float = 2.0) -> tuple[float, float, float]:
    if len(closes) < period:
        mid = closes[-1] if closes else 0.0
        return mid, mid, mid
    window = closes[-period:]
    mean = sum(window) / period
    variance = sum((x - mean) ** 2 for x in window) / period
    sd = math.sqrt(variance)
    return mean - std_dev * sd, mean, mean + std_dev * sd


def calc_atr(candles: List[NormalizedCandle], period: int = 14) -> float:
    if len(candles) < 2:
        return 0.0010
    trs: List[float] = []
    for i in range(1, len(candles)):
        high = candles[i].high
        low = candles[i].low
        prev_close = candles[i - 1].close
        tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
        trs.append(tr)
    window = trs[-period:] if len(trs) >= period else trs
    return sum(window) / len(window)


def calc_adx(candles: List[NormalizedCandle], period: int = 14) -> float:
    if len(candles) < period + 1:
        return 25.0
    plus_dm = 0.0
    minus_dm = 0.0
    tr_sum = 0.0
    for i in range(-period, 0):
        up_move = candles[i].high - candles[i - 1].high
        down_move = candles[i - 1].low - candles[i].low
        if up_move > down_move and up_move > 0:
            plus_dm += up_move
        if down_move > up_move and down_move > 0:
            minus_dm += down_move
        tr = max(
            candles[i].high - candles[i].low,
            abs(candles[i].high - candles[i - 1].close),
            abs(candles[i].low - candles[i - 1].close),
        )
        tr_sum += tr
    if tr_sum <= 0:
        return 20.0
    plus_di = 100.0 * (plus_dm / tr_sum)
    minus_di = 100.0 * (minus_dm / tr_sum)
    denom = plus_di + minus_di
    if denom == 0:
        return 20.0
    dx = 100.0 * abs(plus_di - minus_di) / denom
    return round(dx, 2)
