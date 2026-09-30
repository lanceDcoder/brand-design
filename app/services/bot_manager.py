"""Bot Manager orchestrating bot lifecycles, fault isolation, and config versioning."""
from __future__ import annotations

import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from app.config import BotStatus, EnvironmentMode, SUPPORTED_TIMEFRAMES
from app.execution.engine import ExecutionEngine, ExecutionRecord
from app.mt5.adapter import MT5Adapter
from app.risk.engine import BotRiskConfig, RiskEngine
from app.services.market_data import MarketDataService
from app.strategies.registry import strategy_registry
from app.utils.logging import log_store
from app.utils.time import utc_now


@dataclass
class ManagedBot:
    bot_id: str
    name: str
    strategy_code: str
    strategy_version: str
    config_version: int
    symbol: str
    timeframe: str
    environment: str
    status: BotStatus
    strategy_config: Dict[str, Any]
    risk_per_trade_pct: float = 0.5
    max_positions: int = 2
    max_daily_loss_pct: float = 2.0
    max_spread_pips: float = 2.0
    allowed_sessions: List[str] = field(default_factory=lambda: ["ALL"])
    last_signal: Optional[str] = None
    last_error: Optional[str] = None
    config_history: List[Dict[str, Any]] = field(default_factory=list)
    created_at: datetime = field(default_factory=utc_now)


class BotManager:
    """
    Manages configured strategy bot instances.
    Isolates exceptions per bot so a failing bot never crashes the trading engine.
    """

    def __init__(
        self,
        adapter: MT5Adapter,
        market_data: MarketDataService,
        risk_engine: RiskEngine,
        execution_engine: ExecutionEngine,
    ) -> None:
        self.adapter = adapter
        self.market_data = market_data
        self.risk_engine = risk_engine
        self.execution = execution_engine
        self.bots: Dict[str, ManagedBot] = {}

    def create_bot(
        self,
        name: str,
        strategy_code: str,
        symbol: str,
        timeframe: str = "H1",
        environment: str = "DEMO",
        strategy_config: Optional[Dict[str, Any]] = None,
        risk_per_trade_pct: float = 0.5,
        max_positions: int = 2,
        max_daily_loss_pct: float = 2.0,
        max_spread_pips: float = 2.0,
        allowed_sessions: Optional[List[str]] = None,
    ) -> ManagedBot:
        if not name or not name.strip():
            raise ValueError("Bot name cannot be empty")
        if timeframe.upper() not in SUPPORTED_TIMEFRAMES:
            raise ValueError(f"Invalid timeframe: {timeframe}")
        if risk_per_trade_pct <= 0 or risk_per_trade_pct > 5.0:
            raise ValueError("risk_per_trade_pct must be between 0.01 and 5.0")

        # Validate symbol & strategy
        spec = self.adapter.symbols.get(symbol)
        strat_instance = strategy_registry.instantiate(strategy_code, strategy_config)
        env_mode = EnvironmentMode(environment.upper())
        if env_mode == EnvironmentMode.LIVE and not self.risk_engine.live_mode_unlocked:
            raise PermissionError("Cannot create LIVE bot while LIVE safeguards are locked")

        bot_id = f"BOT-{uuid.uuid4().hex[:8].upper()}"
        bot = ManagedBot(
            bot_id=bot_id,
            name=name.strip(),
            strategy_code=strat_instance.strategy_code,
            strategy_version=strat_instance.version,
            config_version=1,
            symbol=spec.canonical_symbol,
            timeframe=timeframe.upper(),
            environment=env_mode.value,
            status=BotStatus.CREATED,
            strategy_config=dict(strat_instance.config),
            risk_per_trade_pct=risk_per_trade_pct,
            max_positions=max_positions,
            max_daily_loss_pct=max_daily_loss_pct,
            max_spread_pips=max_spread_pips,
            allowed_sessions=allowed_sessions or ["ALL"],
            config_history=[{"version": 1, "strategy_config": dict(strat_instance.config), "risk_per_trade_pct": risk_per_trade_pct}],
        )
        self.bots[bot_id] = bot
        return bot

    def update_bot(self, bot_id: str, updates: Dict[str, Any]) -> ManagedBot:
        bot = self.get_bot(bot_id)
        if "strategy_config" in updates:
            strat = strategy_registry.instantiate(bot.strategy_code, updates["strategy_config"])
            bot.strategy_config = dict(strat.config)
        if "risk_per_trade_pct" in updates:
            val = float(updates["risk_per_trade_pct"])
            if val <= 0 or val > 5.0:
                raise ValueError("Invalid risk_per_trade_pct")
            bot.risk_per_trade_pct = val
        if "max_positions" in updates:
            bot.max_positions = int(updates["max_positions"])
        bot.config_version += 1
        bot.config_history.append({
            "version": bot.config_version,
            "strategy_config": dict(bot.strategy_config),
            "risk_per_trade_pct": bot.risk_per_trade_pct,
        })
        return bot

    def start_bot(self, bot_id: str) -> ManagedBot:
        bot = self.get_bot(bot_id)
        if self.risk_engine.emergency_stop_active:
            bot.status = BotStatus.EMERGENCY_STOP
            raise RuntimeError("Cannot start bot while Emergency Stop is active")
        bot.status = BotStatus.RUNNING
        return bot

    def stop_bot(self, bot_id: str) -> ManagedBot:
        bot = self.get_bot(bot_id)
        bot.status = BotStatus.STOPPED
        return bot

    def pause_bot(self, bot_id: str) -> ManagedBot:
        bot = self.get_bot(bot_id)
        bot.status = BotStatus.PAUSED
        return bot

    def resume_bot(self, bot_id: str) -> ManagedBot:
        bot = self.get_bot(bot_id)
        if self.risk_engine.emergency_stop_active:
            raise RuntimeError("Cannot resume bot while Emergency Stop is active")
        bot.status = BotStatus.RUNNING
        return bot

    def trigger_emergency_stop_all(self, reason: str = "Operator triggered global emergency stop") -> None:
        self.risk_engine.activate_emergency_stop(reason)
        for bot in self.bots.values():
            if bot.status in (BotStatus.RUNNING, BotStatus.STARTING, BotStatus.PAUSED):
                bot.status = BotStatus.EMERGENCY_STOP

    def evaluate_bot_cycle(
        self,
        bot_id: str,
        account_state: Optional[Dict[str, Any]] = None,
        custom_strategy_callable: Optional[Any] = None,
    ) -> Optional[ExecutionRecord]:
        """
        Execute one evaluation cycle for a single bot.
        Any exception inside the strategy is caught and isolates the bot to ERROR status
        without crashing the trading engine or affecting other bots.
        """
        bot = self.get_bot(bot_id)
        if self.risk_engine.emergency_stop_active:
            bot.status = BotStatus.EMERGENCY_STOP
            return None

        if bot.status != BotStatus.RUNNING:
            return None

        try:
            spec = self.adapter.symbols.get(bot.symbol)
            tick = self.market_data.get_latest_tick(bot.symbol)
            stale = self.market_data.is_tick_stale(tick)
            candles = self.market_data.get_candles(bot.symbol, bot.timeframe, 60)

            acct = account_state or {
                "environment": bot.environment,
                "equity": self.adapter.equity,
                "balance": self.adapter.balance,
                "starting_daily_equity": self.adapter.balance,
                "high_water_mark": max(self.adapter.balance, self.adapter.equity),
                "free_margin": self.adapter.free_margin,
                "margin": self.adapter.margin,
                "leverage": self.adapter.leverage,
            }

            if custom_strategy_callable is not None:
                signal = custom_strategy_callable(candles, tick, spec)
            else:
                strat = strategy_registry.instantiate(bot.strategy_code, bot.strategy_config)
                signal = strat.evaluate(candles, tick, spec, account_equity=float(acct["equity"]))

            bot.last_signal = f"{signal.direction.value}: {signal.reason}"
            bot_risk = BotRiskConfig(
                bot_id=bot.bot_id,
                risk_per_trade_pct=bot.risk_per_trade_pct,
                max_positions=bot.max_positions,
                max_daily_loss_pct=bot.max_daily_loss_pct,
                max_spread_pips=bot.max_spread_pips,
                allowed_sessions=bot.allowed_sessions,
                environment=bot.environment,
                status=bot.status.value,
            )

            exec_rec = self.execution.process_signal(
                signal=signal,
                bot_risk=bot_risk,
                account_state=acct,
                config_version=bot.config_version,
                is_tick_stale=stale,
            )

            # If daily loss limit was breached during evaluation, pause the bot
            if self.risk_engine.daily_loss_halted:
                bot.status = BotStatus.PAUSED

            return exec_rec

        except Exception as exc:
            bot.status = BotStatus.ERROR
            bot.last_error = str(exc)
            log_store.log(
                "trading",
                "ERROR",
                "BotManager",
                f"Isolated exception in bot {bot.name} ({bot.bot_id}): {exc}",
                {"bot_id": bot.bot_id, "error": str(exc)},
                bot_id=bot.bot_id,
                strategy=bot.strategy_code,
                environment=bot.environment,
                traceback_str=traceback.format_exc(),
            )
            return None

    def get_bot(self, bot_id: str) -> ManagedBot:
        if bot_id not in self.bots:
            raise KeyError(f"Bot not found: {bot_id}")
        return self.bots[bot_id]
