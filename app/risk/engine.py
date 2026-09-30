"""Risk Engine, Position Sizing, Currency Exposure, Daily Loss, Drawdown, and Live Safeguards."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from app.config import BotStatus, EnvironmentMode, GlobalRiskConfig, SignalDirection
from app.mt5.adapter import NormalizedTick
from app.mt5.symbols import SymbolRegistry, SymbolSpec
from app.strategies.base import StrategySignal
from app.utils.logging import log_store
from app.utils.time import is_session_permitted


@dataclass
class BotRiskConfig:
    bot_id: str
    risk_per_trade_pct: float = 0.5
    max_positions: int = 2
    max_daily_loss_pct: float = 2.0
    max_spread_pips: float = 2.0
    allowed_sessions: List[str] = field(default_factory=lambda: ["ALL"])
    environment: str = "DEMO"
    status: str = BotStatus.RUNNING.value


@dataclass
class RiskDecision:
    approved: bool
    calculated_volume: float
    effective_risk_pct: float
    rejection_rule: Optional[str] = None
    reason: str = "Approved by Risk Engine"
    currency_exposure: Dict[str, Dict[str, float]] = field(default_factory=dict)
    details: Dict[str, Any] = field(default_factory=dict)


def calculate_position_size(
    account_equity: float,
    risk_pct: float,
    entry_price: float,
    stop_loss_price: float,
    symbol_spec: SymbolSpec,
    global_max_lot: float = 10.0,
    volume_multiplier: float = 1.0,
) -> float:
    """
    Contract-aware risk-based position sizing.
    Uses symbol tick_size, tick_value, min_volume, max_volume, and volume_step.
    Never assumes 1 pip = fixed dollar value.
    """
    if account_equity <= 0 or risk_pct <= 0:
        raise ValueError("Account equity and risk_pct must be positive")
    price_distance = abs(entry_price - stop_loss_price)
    if price_distance <= 0:
        raise ValueError("Stop loss distance must be greater than zero")

    ticks_at_risk = price_distance / symbol_spec.tick_size
    if ticks_at_risk <= 0 or symbol_spec.tick_value <= 0:
        raise ValueError("Invalid symbol tick specification")

    risk_amount_usd = account_equity * (risk_pct / 100.0)
    loss_per_lot = ticks_at_risk * symbol_spec.tick_value
    raw_volume = (risk_amount_usd / loss_per_lot) * max(0.1, volume_multiplier)

    max_allowed = min(symbol_spec.max_volume, global_max_lot)
    if raw_volume < symbol_spec.min_volume:
        return 0.0

    capped = min(raw_volume, max_allowed)
    steps = math.floor((capped + 1e-9) / symbol_spec.volume_step)
    stepped_volume = round(steps * symbol_spec.volume_step, 2)
    if stepped_volume < symbol_spec.min_volume:
        return 0.0
    return stepped_volume


class CurrencyExposureCalculator:
    """
    Calculates long, short, net, and percentage exposure by individual currency
    across all open Forex positions and optionally a proposed trade.
    Example: EURUSD BUY + GBPUSD BUY + EURJPY BUY creates overlapping exposure to EUR, GBP, USD, JPY.
    """

    def __init__(self, symbol_registry: SymbolRegistry) -> None:
        self.symbols = symbol_registry

    def calculate(
        self,
        open_positions: List[Dict[str, Any]],
        account_equity: float,
        proposed_trade: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Dict[str, float]]:
        exposure: Dict[str, Dict[str, float]] = {}
        eq = max(account_equity, 1.0)

        all_items = list(open_positions)
        if proposed_trade:
            all_items.append(proposed_trade)

        for pos in all_items:
            spec = self.symbols.get(pos["symbol"])
            volume = float(pos["volume"])
            side = str(pos["side"]).upper()
            # Approximate USD notional per standard lot ($100,000 contract size)
            notional_usd = volume * spec.contract_size

            for ccy in (spec.base_currency, spec.quote_currency):
                if ccy not in exposure:
                    exposure[ccy] = {
                        "long_usd": 0.0,
                        "short_usd": 0.0,
                        "net_usd": 0.0,
                        "gross_usd": 0.0,
                        "exposure_pct": 0.0,
                    }

            if side == "BUY":
                exposure[spec.base_currency]["long_usd"] += notional_usd
                exposure[spec.quote_currency]["short_usd"] += notional_usd
            else:
                exposure[spec.base_currency]["short_usd"] += notional_usd
                exposure[spec.quote_currency]["long_usd"] += notional_usd

        for ccy, data in exposure.items():
            data["net_usd"] = round(data["long_usd"] - data["short_usd"], 2)
            data["gross_usd"] = round(data["long_usd"] + data["short_usd"], 2)
            # Express directional concentration relative to leveraged equity capacity (10x baseline)
            data["exposure_pct"] = round((abs(data["net_usd"]) / (eq * 10.0)) * 100.0, 2)

        return exposure


class RiskEngine:
    """
    Central Risk Engine.
    Every proposed trade MUST pass through evaluate_signal before execution.
    Enforces stricter of Bot-level vs Global risk limits.
    """

    def __init__(
        self,
        global_config: Optional[GlobalRiskConfig] = None,
        symbol_registry: Optional[SymbolRegistry] = None,
    ) -> None:
        self.config = global_config or GlobalRiskConfig()
        self.symbols = symbol_registry or SymbolRegistry()
        self.exposure_calc = CurrencyExposureCalculator(self.symbols)

        self.emergency_stop_active: bool = False
        self.trading_disabled_by_drawdown: bool = False
        self.daily_loss_halted: bool = False
        self.live_mode_unlocked: bool = False
        self.risk_events: List[Dict[str, Any]] = []

    def activate_emergency_stop(self, reason: str = "Manual operator activation") -> None:
        self.emergency_stop_active = True
        self._record_event(None, None, "EMERGENCY_STOP", "HALTED", reason)

    def reset_emergency_stop(self, confirmation: str) -> bool:
        if confirmation != "CONFIRM_RESET_EMERGENCY_STOP":
            raise ValueError("Invalid confirmation token to reset emergency stop")
        self.emergency_stop_active = False
        self._record_event(None, None, "EMERGENCY_STOP_RESET", "APPROVED", "Emergency stop reset by operator")
        return True

    def reset_drawdown_lock(self, confirmation: str) -> bool:
        if confirmation != "CONFIRM_RESET_DRAWDOWN":
            raise ValueError("Invalid confirmation token to reset drawdown lock")
        self.trading_disabled_by_drawdown = False
        self._record_event(None, None, "DRAWDOWN_LOCK_RESET", "APPROVED", "Drawdown lock explicitly reset")
        return True

    def verify_live_trading_safeguards(
        self,
        allow_live_flag: bool,
        account_verified: bool,
        broker_account_id: str,
        confirmation_token: str,
    ) -> tuple[bool, str]:
        if self.emergency_stop_active:
            return False, "Cannot enable LIVE trading while Emergency Stop is active"
        if not allow_live_flag:
            return False, "ALLOW_LIVE_TRADING environment safeguard is false"
        if not account_verified or not broker_account_id:
            return False, "Broker account verification failed or missing account ID"
        if confirmation_token != "ENABLE_LIVE_TRADING_CONFIRMED":
            return False, "Explicit LIVE confirmation token mismatch"
        if self.config.max_daily_loss_pct <= 0 or self.config.max_drawdown_pct <= 0:
            return False, "Daily loss and maximum drawdown limits must be positive"
        self.live_mode_unlocked = True
        self._record_event(None, None, "LIVE_SAFEGUARD_UNLOCK", "APPROVED", f"LIVE mode unlocked for {broker_account_id}")
        return True, "LIVE trading safeguards verified"

    def evaluate_signal(
        self,
        signal: StrategySignal,
        bot_risk: BotRiskConfig,
        tick: NormalizedTick,
        account_state: Dict[str, Any],
        open_positions: List[Dict[str, Any]],
        is_tick_stale: bool = False,
        mt5_connected: bool = True,
    ) -> RiskDecision:
        # 1. Global Emergency Stop
        if self.emergency_stop_active or account_state.get("emergency_stop", False):
            return self._reject(bot_risk.bot_id, signal.symbol, "EMERGENCY_STOP", "Global Emergency Stop is active")

        # 2. Bot lifecycle state check
        if bot_risk.status != BotStatus.RUNNING.value:
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "BOT_STATUS_INACTIVE",
                f"Bot status is {bot_risk.status} (must be RUNNING)",
            )

        # 3. MT5 Connection check
        if not mt5_connected and bot_risk.environment in (EnvironmentMode.DEMO.value, EnvironmentMode.LIVE.value):
            return self._reject(bot_risk.bot_id, signal.symbol, "MT5_DISCONNECTED", "MT5 connection is unavailable")

        # 4. Environment & LIVE mode safeguard check
        account_env = account_state.get("environment", "DEMO")
        if bot_risk.environment != account_env and bot_risk.environment not in ("PAPER", "BACKTEST"):
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "ENVIRONMENT_MISMATCH",
                f"Bot environment ({bot_risk.environment}) does not match account environment ({account_env})",
            )
        if bot_risk.environment == EnvironmentMode.LIVE.value and not self.live_mode_unlocked:
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "LIVE_SAFEGUARD_LOCKED",
                "LIVE trading is disabled by default until all LIVE safeguards are verified",
            )

        # 5. Stale market data check
        if is_tick_stale:
            return self._reject(bot_risk.bot_id, signal.symbol, "STALE_MARKET_DATA", "Market data tick is stale")

        # Allow EXIT signals even when risk limits are tight
        if signal.direction == SignalDirection.EXIT:
            return RiskDecision(approved=True, calculated_volume=0.0, effective_risk_pct=0.0, reason="EXIT signal approved")

        if signal.direction == SignalDirection.HOLD:
            return self._reject(bot_risk.bot_id, signal.symbol, "HOLD_SIGNAL", "Signal is HOLD (no trade action)")

        # 6. Symbol validation
        try:
            spec = self.symbols.get(signal.symbol)
        except ValueError as exc:
            return self._reject(bot_risk.bot_id, signal.symbol, "INVALID_SYMBOL", str(exc))

        # 7. Session restriction check
        if not is_session_permitted(bot_risk.allowed_sessions, tick.timestamp):
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "SESSION_RESTRICTED",
                f"Trading not permitted in current UTC session (allowed: {bot_risk.allowed_sessions})",
            )

        # 8. Spread protection (stricter of Bot vs Symbol vs Global)
        effective_max_spread = min(
            bot_risk.max_spread_pips,
            spec.max_spread_pips,
            self.config.default_max_spread_pips,
        )
        if tick.spread_pips > effective_max_spread:
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "EXCESSIVE_SPREAD",
                f"Current spread ({tick.spread_pips} pips) exceeds limit ({effective_max_spread} pips)",
            )

        # 9. Account Equity, Drawdown & Daily Loss checks
        equity = float(account_state.get("equity", 100000.0))
        starting_daily_equity = float(account_state.get("starting_daily_equity", equity))
        high_water_mark = max(float(account_state.get("high_water_mark", equity)), equity)
        free_margin = float(account_state.get("free_margin", equity))
        margin = float(account_state.get("margin", 0.0))

        # Maximum Drawdown from HWM
        drawdown_pct = ((high_water_mark - equity) / high_water_mark * 100.0) if high_water_mark > 0 else 0.0
        if self.trading_disabled_by_drawdown or drawdown_pct >= self.config.max_drawdown_pct:
            self.trading_disabled_by_drawdown = True
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "MAX_DRAWDOWN_BREACHED",
                f"Account drawdown ({drawdown_pct:.2f}%) reached max limit ({self.config.max_drawdown_pct:.2f}%). Trading disabled.",
            )

        # Daily Loss Limit (stricter of Bot vs Global)
        effective_max_daily_loss_pct = min(bot_risk.max_daily_loss_pct, self.config.max_daily_loss_pct)
        daily_loss_pct = (
            ((starting_daily_equity - equity) / starting_daily_equity * 100.0)
            if starting_daily_equity > 0
            else 0.0
        )
        if daily_loss_pct >= effective_max_daily_loss_pct:
            self.daily_loss_halted = True
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "DAILY_LOSS_LIMIT_REACHED",
                f"Daily loss ({daily_loss_pct:.2f}%) reached limit ({effective_max_daily_loss_pct:.2f}%)",
            )

        # 10. Margin & Free Margin protection
        if free_margin < self.config.min_account_margin_usd:
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "INSUFFICIENT_FREE_MARGIN",
                f"Free margin (${free_margin:.2f}) below minimum (${self.config.min_account_margin_usd:.2f})",
            )
        if margin > 0:
            margin_level_pct = (equity / margin) * 100.0
            if margin_level_pct < self.config.min_free_margin_pct:
                return self._reject(
                    bot_risk.bot_id,
                    signal.symbol,
                    "INSUFFICIENT_MARGIN_LEVEL",
                    f"Margin level ({margin_level_pct:.1f}%) below minimum ({self.config.min_free_margin_pct:.1f}%)",
                )

        # 11. Maximum Open Positions (Global & Bot-level stricter wins)
        if len(open_positions) >= self.config.max_open_positions:
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "MAX_GLOBAL_POSITIONS_REACHED",
                f"Global open positions ({len(open_positions)}) reached limit ({self.config.max_open_positions})",
            )
        bot_positions = [p for p in open_positions if p.get("bot_id") == bot_risk.bot_id]
        effective_bot_max_pos = min(bot_risk.max_positions, self.config.max_open_positions)
        if len(bot_positions) >= effective_bot_max_pos:
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "MAX_BOT_POSITIONS_REACHED",
                f"Bot open positions ({len(bot_positions)}) reached limit ({effective_bot_max_pos})",
            )
        symbol_positions = [
            p for p in open_positions if self.symbols.resolve_canonical(p.get("symbol", "")) == spec.canonical_symbol
        ]
        if len(symbol_positions) >= self.config.max_positions_per_symbol:
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "MAX_SYMBOL_POSITIONS_REACHED",
                f"Positions on {spec.canonical_symbol} ({len(symbol_positions)}) reached limit ({self.config.max_positions_per_symbol})",
            )

        # 12. Stop-Loss & Take-Profit validation
        if self.config.require_stop_loss and signal.stop_loss is None:
            return self._reject(bot_risk.bot_id, signal.symbol, "MISSING_STOP_LOSS", "Stop loss is mandatory")

        if signal.stop_loss is not None:
            sl_dist_pips = abs(signal.entry_price - signal.stop_loss) / spec.pip_size
            if sl_dist_pips < self.config.min_stop_distance_pips:
                return self._reject(
                    bot_risk.bot_id,
                    signal.symbol,
                    "STOP_LOSS_TOO_CLOSE",
                    f"Stop loss distance ({sl_dist_pips:.2f} pips) is closer than minimum ({self.config.min_stop_distance_pips} pips)",
                )
            if signal.direction == SignalDirection.BUY and signal.stop_loss >= signal.entry_price:
                return self._reject(bot_risk.bot_id, signal.symbol, "INVALID_STOP_LOSS", "BUY stop loss must be below entry price")
            if signal.direction == SignalDirection.SELL and signal.stop_loss <= signal.entry_price:
                return self._reject(bot_risk.bot_id, signal.symbol, "INVALID_STOP_LOSS", "SELL stop loss must be above entry price")

        if signal.take_profit is not None:
            if signal.direction == SignalDirection.BUY and signal.take_profit <= signal.entry_price:
                return self._reject(bot_risk.bot_id, signal.symbol, "INVALID_TAKE_PROFIT", "BUY take profit must be above entry price")
            if signal.direction == SignalDirection.SELL and signal.take_profit >= signal.entry_price:
                return self._reject(bot_risk.bot_id, signal.symbol, "INVALID_TAKE_PROFIT", "SELL take profit must be below entry price")

        # 13. Position Sizing (Stricter of Bot Risk % vs Global Risk %)
        effective_risk_pct = min(bot_risk.risk_per_trade_pct, self.config.max_risk_per_trade_pct)
        sl_price = signal.stop_loss if signal.stop_loss is not None else (
            signal.entry_price - 20 * spec.pip_size if signal.direction == SignalDirection.BUY else signal.entry_price + 20 * spec.pip_size
        )
        volume = calculate_position_size(
            account_equity=equity,
            risk_pct=effective_risk_pct,
            entry_price=signal.entry_price,
            stop_loss_price=sl_price,
            symbol_spec=spec,
            global_max_lot=self.config.max_lot_size,
            volume_multiplier=signal.suggested_volume_multiplier,
        )
        if volume < spec.min_volume:
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "INVALID_LOT_SIZE",
                f"Calculated volume ({volume}) is below broker minimum lot size ({spec.min_volume})",
            )

        # Required margin check for the new order
        required_margin = (volume * spec.contract_size) / float(account_state.get("leverage", 100))
        if required_margin > free_margin:
            return self._reject(
                bot_risk.bot_id,
                signal.symbol,
                "INSUFFICIENT_MARGIN",
                f"Order requires ${required_margin:.2f} margin but free margin is ${free_margin:.2f}",
            )

        # 14. Currency Exposure Check
        proposed = {
            "symbol": spec.canonical_symbol,
            "side": signal.direction.value,
            "volume": volume,
        }
        exposure_map = self.exposure_calc.calculate(open_positions, equity, proposed_trade=proposed)
        for ccy in (spec.base_currency, spec.quote_currency):
            ccy_exp_pct = exposure_map.get(ccy, {}).get("exposure_pct", 0.0)
            if ccy_exp_pct > self.config.max_currency_exposure_pct:
                return self._reject(
                    bot_risk.bot_id,
                    signal.symbol,
                    "EXCESSIVE_CURRENCY_EXPOSURE",
                    f"{ccy} exposure ({ccy_exp_pct:.2f}%) would exceed limit ({self.config.max_currency_exposure_pct:.2f}%)",
                    exposure=exposure_map,
                )

        self._record_event(
            bot_risk.bot_id,
            spec.canonical_symbol,
            "RISK_APPROVED",
            "APPROVED",
            f"Trade approved: {signal.direction.value} {volume} lots {spec.canonical_symbol} at risk {effective_risk_pct}%",
        )
        return RiskDecision(
            approved=True,
            calculated_volume=volume,
            effective_risk_pct=effective_risk_pct,
            reason="Approved by Risk Engine",
            currency_exposure=exposure_map,
        )

    def _reject(
        self,
        bot_id: Optional[str],
        symbol: Optional[str],
        rule: str,
        reason: str,
        exposure: Optional[Dict[str, Dict[str, float]]] = None,
    ) -> RiskDecision:
        self._record_event(bot_id, symbol, rule, "REJECTED", reason)
        return RiskDecision(
            approved=False,
            calculated_volume=0.0,
            effective_risk_pct=0.0,
            rejection_rule=rule,
            reason=reason,
            currency_exposure=exposure or {},
        )

    def _record_event(
        self,
        bot_id: Optional[str],
        symbol: Optional[str],
        rule_name: str,
        decision: str,
        reason: str,
    ) -> None:
        evt = {
            "bot_id": bot_id,
            "symbol": symbol,
            "rule_name": rule_name,
            "decision": decision,
            "reason": reason,
        }
        self.risk_events.append(evt)
        log_store.log(
            "risk",
            "WARNING" if decision != "APPROVED" else "INFO",
            "RiskEngine",
            f"[{rule_name}] {reason}",
            evt,
            bot_id=bot_id,
        )
