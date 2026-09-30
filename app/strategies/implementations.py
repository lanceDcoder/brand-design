"""Five modular Forex strategies: Trend Following, Breakout, Mean Reversion, Grid, DCA."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from app.config import SignalDirection
from app.mt5.adapter import NormalizedCandle, NormalizedTick
from app.mt5.symbols import SymbolSpec
from app.strategies.base import (
    BaseStrategy,
    StrategySignal,
    calc_adx,
    calc_atr,
    calc_bollinger,
    calc_ema,
    calc_rsi,
)
from app.utils.time import is_session_permitted


class TrendFollowingStrategy(BaseStrategy):
    strategy_code = "TREND_FOLLOWING"
    name = "Trend Following"
    version = "1.2.0"

    @classmethod
    def default_config(cls) -> Dict[str, Any]:
        return {
            "fast_ema": 9,
            "slow_ema": 21,
            "adx_period": 14,
            "min_adx": 20.0,
            "atr_period": 14,
            "sl_atr_mult": 1.8,
            "tp_atr_mult": 3.0,
        }

    @classmethod
    def config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "fast_ema": {"type": "integer", "minimum": 2, "maximum": 100, "default": 9, "label": "Fast EMA Period"},
                "slow_ema": {"type": "integer", "minimum": 5, "maximum": 250, "default": 21, "label": "Slow EMA Period"},
                "adx_period": {"type": "integer", "minimum": 5, "maximum": 50, "default": 14, "label": "ADX Period"},
                "min_adx": {"type": "number", "minimum": 5.0, "maximum": 60.0, "default": 20.0, "label": "Minimum ADX"},
                "atr_period": {"type": "integer", "minimum": 5, "maximum": 50, "default": 14, "label": "ATR Period"},
                "sl_atr_mult": {"type": "number", "minimum": 0.5, "maximum": 10.0, "default": 1.8, "label": "Stop Loss ATR Multiplier"},
                "tp_atr_mult": {"type": "number", "minimum": 0.5, "maximum": 20.0, "default": 3.0, "label": "Take Profit ATR Multiplier"},
            },
        }

    def validate_config(self) -> None:
        super().validate_config()
        if self.config["fast_ema"] >= self.config["slow_ema"]:
            raise ValueError("fast_ema must be strictly less than slow_ema")

    def evaluate(
        self,
        candles: List[NormalizedCandle],
        tick: NormalizedTick,
        symbol_spec: SymbolSpec,
        open_positions: Optional[List[Dict[str, Any]]] = None,
        account_equity: float = 100000.0,
    ) -> StrategySignal:
        tf = candles[-1].timeframe if candles else "H1"
        min_bars = int(self.config["slow_ema"]) + 2
        if len(candles) < min_bars:
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                f"Insufficient candles ({len(candles)} < {min_bars})", 0.0, timestamp=tick.timestamp
            )

        closes = [c.close for c in candles]
        fast = calc_ema(closes, int(self.config["fast_ema"]))
        slow = calc_ema(closes, int(self.config["slow_ema"]))
        adx = calc_adx(candles, int(self.config["adx_period"]))
        atr = max(calc_atr(candles, int(self.config["atr_period"])), symbol_spec.pip_size * 5)

        bull_cross = fast[-2] <= slow[-2] and fast[-1] > slow[-1]
        bear_cross = fast[-2] >= slow[-2] and fast[-1] < slow[-1]
        strong_bull = fast[-1] > slow[-1] and (fast[-1] - slow[-1]) > (0.15 * atr)
        strong_bear = fast[-1] < slow[-1] and (slow[-1] - fast[-1]) > (0.15 * atr)

        if adx < float(self.config["min_adx"]):
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                f"ADX ({adx:.1f}) below trend threshold ({self.config['min_adx']})", 0.3, timestamp=tick.timestamp
            )

        sl_dist = atr * float(self.config["sl_atr_mult"])
        tp_dist = atr * float(self.config["tp_atr_mult"])

        if bull_cross or strong_bull:
            entry = tick.ask
            return self._make_signal(
                SignalDirection.BUY,
                symbol_spec,
                tf,
                entry,
                entry - sl_dist,
                entry + tp_dist,
                f"EMA({self.config['fast_ema']}/{self.config['slow_ema']}) bullish alignment with ADX={adx:.1f}",
                0.82,
                timestamp=tick.timestamp,
            )
        if bear_cross or strong_bear:
            entry = tick.bid
            return self._make_signal(
                SignalDirection.SELL,
                symbol_spec,
                tf,
                entry,
                entry + sl_dist,
                entry - tp_dist,
                f"EMA({self.config['fast_ema']}/{self.config['slow_ema']}) bearish alignment with ADX={adx:.1f}",
                0.82,
                timestamp=tick.timestamp,
            )

        return self._make_signal(
            SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
            "No EMA trend signal trigger", 0.4, timestamp=tick.timestamp
        )


class BreakoutStrategy(BaseStrategy):
    strategy_code = "BREAKOUT"
    name = "Breakout"
    version = "1.1.0"

    @classmethod
    def default_config(cls) -> Dict[str, Any]:
        return {
            "lookback_bars": 20,
            "atr_period": 14,
            "min_atr_pips": 4.0,
            "max_spread_pips": 2.2,
            "allowed_sessions": ["LONDON", "NEW_YORK", "LONDON_NY_OVERLAP"],
            "sl_pips": 20.0,
            "tp_pips": 45.0,
        }

    @classmethod
    def config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "lookback_bars": {"type": "integer", "minimum": 5, "maximum": 200, "default": 20, "label": "Channel Lookback Bars"},
                "atr_period": {"type": "integer", "minimum": 5, "maximum": 50, "default": 14, "label": "ATR Period"},
                "min_atr_pips": {"type": "number", "minimum": 0.5, "maximum": 50.0, "default": 4.0, "label": "Minimum ATR (pips)"},
                "max_spread_pips": {"type": "number", "minimum": 0.2, "maximum": 10.0, "default": 2.2, "label": "Max Spread Filter (pips)"},
                "sl_pips": {"type": "number", "minimum": 3.0, "maximum": 200.0, "default": 20.0, "label": "Stop Loss (pips)"},
                "tp_pips": {"type": "number", "minimum": 5.0, "maximum": 400.0, "default": 45.0, "label": "Take Profit (pips)"},
            },
        }

    def evaluate(
        self,
        candles: List[NormalizedCandle],
        tick: NormalizedTick,
        symbol_spec: SymbolSpec,
        open_positions: Optional[List[Dict[str, Any]]] = None,
        account_equity: float = 100000.0,
    ) -> StrategySignal:
        tf = candles[-1].timeframe if candles else "H1"
        lookback = int(self.config["lookback_bars"])
        if len(candles) < lookback + 2:
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                "Insufficient lookback bars for breakout calculation", 0.0, timestamp=tick.timestamp
            )

        if tick.spread_pips > float(self.config["max_spread_pips"]):
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                f"Spread {tick.spread_pips} pips exceeds breakout filter {self.config['max_spread_pips']}",
                0.1, timestamp=tick.timestamp
            )

        allowed_sessions = self.config.get("allowed_sessions", ["ALL"])
        if not is_session_permitted(allowed_sessions, tick.timestamp):
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                "Current market session outside permitted breakout sessions", 0.1, timestamp=tick.timestamp
            )

        atr = calc_atr(candles, int(self.config["atr_period"]))
        atr_pips = atr / symbol_spec.pip_size
        if atr_pips < float(self.config["min_atr_pips"]):
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                f"ATR ({atr_pips:.1f} pips) below minimum volatility filter", 0.2, timestamp=tick.timestamp
            )

        # Strictly look at prior closed candles before the current bar to prevent look-ahead
        prior_window = candles[-(lookback + 1):-1]
        prev_high = max(c.high for c in prior_window)
        prev_low = min(c.low for c in prior_window)
        last_close = candles[-1].close

        sl_dist = float(self.config["sl_pips"]) * symbol_spec.pip_size
        tp_dist = float(self.config["tp_pips"]) * symbol_spec.pip_size

        if last_close > prev_high:
            entry = tick.ask
            return self._make_signal(
                SignalDirection.BUY,
                symbol_spec,
                tf,
                entry,
                entry - sl_dist,
                entry + tp_dist,
                f"Bullish breakout above {lookback}-bar high ({prev_high:.5f})",
                0.85,
                timestamp=tick.timestamp,
            )
        if last_close < prev_low:
            entry = tick.bid
            return self._make_signal(
                SignalDirection.SELL,
                symbol_spec,
                tf,
                entry,
                entry + sl_dist,
                entry - tp_dist,
                f"Bearish breakout below {lookback}-bar low ({prev_low:.5f})",
                0.85,
                timestamp=tick.timestamp,
            )

        return self._make_signal(
            SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
            f"Price inside {lookback}-bar channel [{prev_low:.5f}, {prev_high:.5f}]", 0.35, timestamp=tick.timestamp
        )


class MeanReversionStrategy(BaseStrategy):
    strategy_code = "MEAN_REVERSION"
    name = "Mean Reversion"
    version = "1.1.0"

    @classmethod
    def default_config(cls) -> Dict[str, Any]:
        return {
            "rsi_period": 14,
            "rsi_oversold": 30.0,
            "rsi_overbought": 70.0,
            "bb_period": 20,
            "bb_std_dev": 2.0,
            "sl_pips": 18.0,
            "tp_pips": 25.0,
            "max_holding_bars": 24,
        }

    @classmethod
    def config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "rsi_period": {"type": "integer", "minimum": 3, "maximum": 50, "default": 14, "label": "RSI Period"},
                "rsi_oversold": {"type": "number", "minimum": 5.0, "maximum": 45.0, "default": 30.0, "label": "RSI Oversold Threshold"},
                "rsi_overbought": {"type": "number", "minimum": 55.0, "maximum": 95.0, "default": 70.0, "label": "RSI Overbought Threshold"},
                "bb_period": {"type": "integer", "minimum": 5, "maximum": 100, "default": 20, "label": "Bollinger Band Period"},
                "bb_std_dev": {"type": "number", "minimum": 1.0, "maximum": 4.0, "default": 2.0, "label": "Bollinger Std Dev"},
                "sl_pips": {"type": "number", "minimum": 3.0, "maximum": 150.0, "default": 18.0, "label": "Stop Loss (pips)"},
                "tp_pips": {"type": "number", "minimum": 3.0, "maximum": 200.0, "default": 25.0, "label": "Take Profit (pips)"},
                "max_holding_bars": {"type": "integer", "minimum": 1, "maximum": 500, "default": 24, "label": "Max Holding Time (bars)"},
            },
        }

    def evaluate(
        self,
        candles: List[NormalizedCandle],
        tick: NormalizedTick,
        symbol_spec: SymbolSpec,
        open_positions: Optional[List[Dict[str, Any]]] = None,
        account_equity: float = 100000.0,
    ) -> StrategySignal:
        tf = candles[-1].timeframe if candles else "H1"
        min_len = max(int(self.config["rsi_period"]) + 2, int(self.config["bb_period"]) + 1)
        if len(candles) < min_len:
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                "Insufficient bars for RSI/Bollinger mean reversion", 0.0, timestamp=tick.timestamp
            )

        # Check max holding time on existing positions
        if open_positions:
            for pos in open_positions:
                bars_held = pos.get("bars_held", 0)
                if bars_held >= int(self.config["max_holding_bars"]):
                    return self._make_signal(
                        SignalDirection.EXIT, symbol_spec, tf, tick.mid, None, None,
                        f"Max holding time ({self.config['max_holding_bars']} bars) reached", 0.90, timestamp=tick.timestamp
                    )

        closes = [c.close for c in candles]
        rsi = calc_rsi(closes, int(self.config["rsi_period"]))
        lower_bb, mid_bb, upper_bb = calc_bollinger(
            closes, int(self.config["bb_period"]), float(self.config["bb_std_dev"])
        )
        last_close = closes[-1]

        sl_dist = float(self.config["sl_pips"]) * symbol_spec.pip_size
        tp_dist = float(self.config["tp_pips"]) * symbol_spec.pip_size

        if last_close <= lower_bb and rsi <= float(self.config["rsi_oversold"]):
            entry = tick.ask
            return self._make_signal(
                SignalDirection.BUY,
                symbol_spec,
                tf,
                entry,
                entry - sl_dist,
                max(mid_bb, entry + tp_dist),
                f"Oversold Mean Reversion: RSI={rsi:.1f} <= {self.config['rsi_oversold']} & Close below Lower BB",
                0.80,
                timestamp=tick.timestamp,
            )
        if last_close >= upper_bb and rsi >= float(self.config["rsi_overbought"]):
            entry = tick.bid
            return self._make_signal(
                SignalDirection.SELL,
                symbol_spec,
                tf,
                entry,
                entry + sl_dist,
                min(mid_bb, entry - tp_dist),
                f"Overbought Mean Reversion: RSI={rsi:.1f} >= {self.config['rsi_overbought']} & Close above Upper BB",
                0.80,
                timestamp=tick.timestamp,
            )

        return self._make_signal(
            SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
            f"Mean Reversion neutral (RSI={rsi:.1f})", 0.3, timestamp=tick.timestamp
        )


class GridStrategy(BaseStrategy):
    strategy_code = "GRID"
    name = "Bounded Grid"
    version = "1.1.0"

    @classmethod
    def default_config(cls) -> Dict[str, Any]:
        return {
            "grid_spacing_pips": 15.0,
            "num_levels": 4,
            "max_positions": 4,
            "take_profit_pips": 18.0,
            "stop_loss_pips": 45.0,
            "direction": "BOTH",  # BUY_ONLY | SELL_ONLY | BOTH
            "max_exposure_lots": 1.0,
        }

    @classmethod
    def config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "grid_spacing_pips": {"type": "number", "minimum": 3.0, "maximum": 100.0, "default": 15.0, "label": "Grid Spacing (pips)"},
                "num_levels": {"type": "integer", "minimum": 1, "maximum": 10, "default": 4, "label": "Number of Grid Levels"},
                "max_positions": {"type": "integer", "minimum": 1, "maximum": 10, "default": 4, "label": "Max Grid Positions"},
                "take_profit_pips": {"type": "number", "minimum": 4.0, "maximum": 200.0, "default": 18.0, "label": "Take Profit per Level (pips)"},
                "stop_loss_pips": {"type": "number", "minimum": 10.0, "maximum": 300.0, "default": 45.0, "label": "Hard Stop Loss (pips)"},
                "direction": {"type": "string", "default": "BOTH", "label": "Grid Direction (BUY_ONLY/SELL_ONLY/BOTH)"},
                "max_exposure_lots": {"type": "number", "minimum": 0.01, "maximum": 10.0, "default": 1.0, "label": "Max Total Grid Exposure (Lots)"},
            },
        }

    def evaluate(
        self,
        candles: List[NormalizedCandle],
        tick: NormalizedTick,
        symbol_spec: SymbolSpec,
        open_positions: Optional[List[Dict[str, Any]]] = None,
        account_equity: float = 100000.0,
    ) -> StrategySignal:
        tf = candles[-1].timeframe if candles else "H1"
        positions = open_positions or []
        max_pos = min(int(self.config["max_positions"]), int(self.config["num_levels"]))
        if len(positions) >= max_pos:
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                f"Grid max positions ({max_pos}) reached — risk cap active", 0.0, timestamp=tick.timestamp
            )

        total_volume = sum(float(p.get("volume", 0.0)) for p in positions)
        if total_volume >= float(self.config["max_exposure_lots"]):
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                f"Grid exposure cap ({self.config['max_exposure_lots']} lots) reached", 0.0, timestamp=tick.timestamp
            )

        if len(candles) < 10:
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                "Insufficient candles for Grid anchor calculation", 0.0, timestamp=tick.timestamp
            )

        anchor_price = sum(c.close for c in candles[-10:]) / 10.0
        spacing = float(self.config["grid_spacing_pips"]) * symbol_spec.pip_size
        sl_dist = float(self.config["stop_loss_pips"]) * symbol_spec.pip_size
        tp_dist = float(self.config["take_profit_pips"]) * symbol_spec.pip_size
        direction_cfg = str(self.config.get("direction", "BOTH")).upper()

        deviation = candles[-1].close - anchor_price
        if deviation <= -spacing and direction_cfg in ("BOTH", "BUY_ONLY"):
            entry = tick.ask
            return self._make_signal(
                SignalDirection.BUY,
                symbol_spec,
                tf,
                entry,
                entry - sl_dist,
                entry + tp_dist,
                f"Grid lower level triggered ({abs(deviation)/symbol_spec.pip_size:.1f} pips below anchor)",
                0.76,
                timestamp=tick.timestamp,
            )
        if deviation >= spacing and direction_cfg in ("BOTH", "SELL_ONLY"):
            entry = tick.bid
            return self._make_signal(
                SignalDirection.SELL,
                symbol_spec,
                tf,
                entry,
                entry + sl_dist,
                entry - tp_dist,
                f"Grid upper level triggered ({deviation/symbol_spec.pip_size:.1f} pips above anchor)",
                0.76,
                timestamp=tick.timestamp,
            )

        return self._make_signal(
            SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
            "Price within inner grid band", 0.3, timestamp=tick.timestamp
        )


class DCAStrategy(BaseStrategy):
    strategy_code = "DCA"
    name = "Controlled DCA"
    version = "1.1.0"

    @classmethod
    def default_config(cls) -> Dict[str, Any]:
        return {
            "averaging_distance_pips": 20.0,
            "max_additions": 3,
            "size_multiplier": 1.25,
            "max_exposure_lots": 1.5,
            "stop_loss_pips": 60.0,
            "take_profit_pips": 30.0,
            "max_account_loss_pct": 2.0,
        }

    @classmethod
    def config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "averaging_distance_pips": {"type": "number", "minimum": 5.0, "maximum": 150.0, "default": 20.0, "label": "Averaging Step Distance (pips)"},
                "max_additions": {"type": "integer", "minimum": 1, "maximum": 5, "default": 3, "label": "Maximum DCA Additions"},
                "size_multiplier": {"type": "number", "minimum": 1.0, "maximum": 2.0, "default": 1.25, "label": "Position Size Multiplier (capped <= 2.0)"},
                "max_exposure_lots": {"type": "number", "minimum": 0.01, "maximum": 10.0, "default": 1.5, "label": "Maximum Total Exposure (Lots)"},
                "stop_loss_pips": {"type": "number", "minimum": 10.0, "maximum": 300.0, "default": 60.0, "label": "Basket Stop Loss (pips)"},
                "take_profit_pips": {"type": "number", "minimum": 5.0, "maximum": 200.0, "default": 30.0, "label": "Basket Take Profit (pips)"},
                "max_account_loss_pct": {"type": "number", "minimum": 0.25, "maximum": 5.0, "default": 2.0, "label": "Max Basket Account Loss (%)"},
            },
        }

    def evaluate(
        self,
        candles: List[NormalizedCandle],
        tick: NormalizedTick,
        symbol_spec: SymbolSpec,
        open_positions: Optional[List[Dict[str, Any]]] = None,
        account_equity: float = 100000.0,
    ) -> StrategySignal:
        tf = candles[-1].timeframe if candles else "H1"
        positions = open_positions or []
        max_additions = int(self.config["max_additions"])

        # Check uncontrolled loss safeguard first
        unrealized_loss = sum(float(p.get("unrealized_pnl", 0.0)) for p in positions)
        max_loss_usd = account_equity * (float(self.config["max_account_loss_pct"]) / 100.0)
        if unrealized_loss < 0 and abs(unrealized_loss) >= max_loss_usd:
            return self._make_signal(
                SignalDirection.EXIT, symbol_spec, tf, tick.mid, None, None,
                f"DCA emergency basket exit: unrealized loss ${abs(unrealized_loss):.2f} >= cap ${max_loss_usd:.2f}",
                0.98, timestamp=tick.timestamp
            )

        if len(positions) > max_additions:
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                f"DCA max additions ({max_additions}) reached — averaging halted", 0.0, timestamp=tick.timestamp
            )

        total_volume = sum(float(p.get("volume", 0.0)) for p in positions)
        if total_volume >= float(self.config["max_exposure_lots"]):
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                f"DCA max exposure ({self.config['max_exposure_lots']} lots) reached", 0.0, timestamp=tick.timestamp
            )

        sl_dist = float(self.config["stop_loss_pips"]) * symbol_spec.pip_size
        tp_dist = float(self.config["take_profit_pips"]) * symbol_spec.pip_size
        step_dist = float(self.config["averaging_distance_pips"]) * symbol_spec.pip_size

        if not positions:
            if len(candles) < 5:
                return self._make_signal(
                    SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                    "Insufficient candles for initial DCA entry", 0.0, timestamp=tick.timestamp
                )
            closes = [c.close for c in candles]
            rsi = calc_rsi(closes, 14)
            if rsi < 42.0 or closes[-1] > closes[-2]:
                entry = tick.ask
                return self._make_signal(
                    SignalDirection.BUY,
                    symbol_spec,
                    tf,
                    entry,
                    entry - sl_dist,
                    entry + tp_dist,
                    "DCA initial base position entry",
                    0.75,
                    multiplier=1.0,
                    timestamp=tick.timestamp,
                )
            return self._make_signal(
                SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
                "Awaiting initial DCA entry setup", 0.3, timestamp=tick.timestamp
            )

        # Evaluate controlled addition step
        last_entry = float(positions[-1].get("entry_price", tick.mid))
        side = str(positions[0].get("side", "BUY")).upper()
        addition_num = len(positions)
        multiplier = float(self.config["size_multiplier"]) ** addition_num

        if side == "BUY" and (last_entry - tick.ask) >= step_dist:
            entry = tick.ask
            return self._make_signal(
                SignalDirection.BUY,
                symbol_spec,
                tf,
                entry,
                entry - sl_dist,
                entry + tp_dist,
                f"Controlled DCA addition #{addition_num} at {self.config['averaging_distance_pips']} pips drawdown step",
                0.74,
                multiplier=round(multiplier, 2),
                timestamp=tick.timestamp,
            )
        if side == "SELL" and (tick.bid - last_entry) >= step_dist:
            entry = tick.bid
            return self._make_signal(
                SignalDirection.SELL,
                symbol_spec,
                tf,
                entry,
                entry + sl_dist,
                entry - tp_dist,
                f"Controlled DCA short addition #{addition_num}",
                0.74,
                multiplier=round(multiplier, 2),
                timestamp=tick.timestamp,
            )

        return self._make_signal(
            SignalDirection.HOLD, symbol_spec, tf, tick.mid, None, None,
            "DCA step distance not yet reached", 0.3, timestamp=tick.timestamp
        )
