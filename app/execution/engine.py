"""Execution Engine, Idempotency Guard, Paper Simulator, Reconciliation, and Recovery."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from app.config import EnvironmentMode, OrderState, SignalDirection
from app.mt5.adapter import MT5Adapter
from app.risk.engine import BotRiskConfig, RiskDecision, RiskEngine
from app.strategies.base import StrategySignal
from app.utils.logging import log_store
from app.utils.time import get_active_sessions, utc_now


@dataclass
class ExecutionRecord:
    order_id: str
    execution_request_id: str
    signal_id: str
    bot_id: str
    symbol: str
    side: str
    volume: float
    price: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    status: OrderState
    environment: str
    broker_order_id: Optional[str] = None
    broker_position_id: Optional[str] = None
    rejection_reason: Optional[str] = None
    config_version: int = 1
    created_at: datetime = field(default_factory=utc_now)


class ExecutionEngine:
    """
    Execution Engine mediating between Strategy/Risk and MT5/Paper Simulator.
    Guarantees idempotency and strict risk validation.
    """

    def __init__(self, adapter: MT5Adapter, risk_engine: RiskEngine) -> None:
        self.adapter = adapter
        self.risk_engine = risk_engine

        # Idempotency indexes
        self._processed_signals: Dict[str, ExecutionRecord] = {}
        self._processed_requests: Dict[str, ExecutionRecord] = {}

        # Internal ledgers
        self.orders: Dict[str, ExecutionRecord] = {}
        self.internal_positions: Dict[str, Dict[str, Any]] = {}
        self.paper_positions: Dict[str, Dict[str, Any]] = {}
        self.trade_journal: List[Dict[str, Any]] = []

    def process_signal(
        self,
        signal: StrategySignal,
        bot_risk: BotRiskConfig,
        account_state: Dict[str, Any],
        execution_request_id: Optional[str] = None,
        config_version: int = 1,
        is_tick_stale: bool = False,
    ) -> ExecutionRecord:
        req_id = execution_request_id or f"REQ-{signal.signal_id}"

        # Idempotency check: prevent duplicate order on signal_id or execution_request_id
        if signal.signal_id in self._processed_signals:
            existing = self._processed_signals[signal.signal_id]
            log_store.log(
                "execution",
                "WARNING",
                "ExecutionEngine",
                f"Duplicate signal_id {signal.signal_id} blocked by idempotency guard",
                {"order_id": existing.order_id},
                bot_id=bot_risk.bot_id,
            )
            return existing

        if req_id in self._processed_requests:
            existing = self._processed_requests[req_id]
            log_store.log(
                "execution",
                "WARNING",
                "ExecutionEngine",
                f"Duplicate execution_request_id {req_id} blocked by idempotency guard",
                {"order_id": existing.order_id},
                bot_id=bot_risk.bot_id,
            )
            return existing

        order_id = f"ORD-{uuid.uuid4().hex[:10].upper()}"
        tick = (
            self.adapter.get_tick(signal.symbol)
            if self.adapter.connected and signal.symbol in [s.canonical_symbol for s in self.adapter.symbols.list_all()]
            else self.adapter._tick_overrides.get(signal.symbol)
        )
        if tick is None:
            # Create safe fallback tick for risk evaluation when MT5 is disconnected or symbol invalid
            from app.mt5.adapter import NormalizedTick
            tick = NormalizedTick(
                canonical_symbol=signal.symbol,
                broker_symbol=signal.symbol,
                bid=signal.entry_price,
                ask=signal.entry_price,
                mid=signal.entry_price,
                spread_price=0.0001,
                spread_pips=1.0,
                timestamp=signal.timestamp,
            )

        open_pos_list = (
            list(self.paper_positions.values())
            if bot_risk.environment == EnvironmentMode.PAPER.value
            else list(self.internal_positions.values())
        )

        # Always run through Risk Engine
        decision: RiskDecision = self.risk_engine.evaluate_signal(
            signal=signal,
            bot_risk=bot_risk,
            tick=tick,
            account_state=account_state,
            open_positions=open_pos_list,
            is_tick_stale=is_tick_stale,
            mt5_connected=self.adapter.connected,
        )

        if not decision.approved:
            rec = ExecutionRecord(
                order_id=order_id,
                execution_request_id=req_id,
                signal_id=signal.signal_id,
                bot_id=bot_risk.bot_id,
                symbol=signal.symbol,
                side=signal.direction.value,
                volume=0.0,
                price=signal.entry_price,
                stop_loss=signal.stop_loss,
                take_profit=signal.take_profit,
                status=OrderState.REJECTED,
                environment=bot_risk.environment,
                rejection_reason=decision.reason,
                config_version=config_version,
            )
            self._register_record(rec)
            return rec

        # Handle EXIT signal by closing matching positions for this bot/symbol
        if signal.direction == SignalDirection.EXIT:
            closed_count = self.close_positions_for_bot(bot_risk.bot_id, signal.symbol, bot_risk.environment)
            rec = ExecutionRecord(
                order_id=order_id,
                execution_request_id=req_id,
                signal_id=signal.signal_id,
                bot_id=bot_risk.bot_id,
                symbol=signal.symbol,
                side="EXIT",
                volume=0.0,
                price=signal.entry_price,
                stop_loss=None,
                take_profit=None,
                status=OrderState.FILLED,
                environment=bot_risk.environment,
                rejection_reason=f"Closed {closed_count} position(s)",
                config_version=config_version,
            )
            self._register_record(rec)
            return rec

        volume = decision.calculated_volume

        # PAPER mode execution: simulate locally, NEVER send to MT5 broker
        if bot_risk.environment == EnvironmentMode.PAPER.value:
            paper_pos_id = f"PAPER-POS-{uuid.uuid4().hex[:8].upper()}"
            paper_ord_id = f"PAPER-ORD-{uuid.uuid4().hex[:8].upper()}"
            fill_price = tick.ask if signal.direction == SignalDirection.BUY else tick.bid
            self.paper_positions[paper_pos_id] = {
                "position_id": paper_pos_id,
                "broker_position_id": paper_pos_id,
                "bot_id": bot_risk.bot_id,
                "strategy": signal.strategy_name,
                "config_version": config_version,
                "symbol": signal.symbol,
                "timeframe": signal.timeframe,
                "side": signal.direction.value,
                "volume": volume,
                "entry_price": fill_price,
                "current_price": fill_price,
                "stop_loss": signal.stop_loss,
                "take_profit": signal.take_profit,
                "unrealized_pnl": 0.0,
                "environment": "PAPER",
                "reason": signal.reason,
                "risk_at_entry": decision.effective_risk_pct,
                "equity_at_entry": float(account_state.get("equity", 100000.0)),
                "opened_at": utc_now(),
            }
            rec = ExecutionRecord(
                order_id=order_id,
                execution_request_id=req_id,
                signal_id=signal.signal_id,
                bot_id=bot_risk.bot_id,
                symbol=signal.symbol,
                side=signal.direction.value,
                volume=volume,
                price=fill_price,
                stop_loss=signal.stop_loss,
                take_profit=signal.take_profit,
                status=OrderState.FILLED,
                environment="PAPER",
                broker_order_id=paper_ord_id,
                broker_position_id=paper_pos_id,
                config_version=config_version,
            )
            self._register_record(rec)
            log_store.log(
                "execution",
                "INFO",
                "ExecutionEngine",
                f"PAPER order filled: {signal.direction.value} {volume} {signal.symbol} @ {fill_price}",
                {"order_id": order_id, "environment": "PAPER"},
                bot_id=bot_risk.bot_id,
                strategy=signal.strategy_name,
                environment="PAPER",
            )
            return rec

        # DEMO / LIVE mode execution via MT5 Adapter
        result = self.adapter.submit_order(
            symbol=signal.symbol,
            side=signal.direction.value,
            volume=volume,
            order_type="MARKET",
            price=signal.entry_price,
            stop_loss=signal.stop_loss,
            take_profit=signal.take_profit,
            bot_id=bot_risk.bot_id,
        )

        if not result.success:
            rec = ExecutionRecord(
                order_id=order_id,
                execution_request_id=req_id,
                signal_id=signal.signal_id,
                bot_id=bot_risk.bot_id,
                symbol=signal.symbol,
                side=signal.direction.value,
                volume=volume,
                price=signal.entry_price,
                stop_loss=signal.stop_loss,
                take_profit=signal.take_profit,
                status=result.status,
                environment=bot_risk.environment,
                rejection_reason=result.error_message,
                config_version=config_version,
            )
            self._register_record(rec)
            return rec

        pos_id = result.broker_position_id or f"POS-{uuid.uuid4().hex[:8].upper()}"
        self.internal_positions[pos_id] = {
            "position_id": pos_id,
            "broker_position_id": pos_id,
            "bot_id": bot_risk.bot_id,
            "strategy": signal.strategy_name,
            "config_version": config_version,
            "symbol": signal.symbol,
            "timeframe": signal.timeframe,
            "side": signal.direction.value,
            "volume": result.filled_volume,
            "entry_price": result.fill_price or signal.entry_price,
            "current_price": result.fill_price or signal.entry_price,
            "stop_loss": signal.stop_loss,
            "take_profit": signal.take_profit,
            "unrealized_pnl": 0.0,
            "environment": bot_risk.environment,
            "reason": signal.reason,
            "risk_at_entry": decision.effective_risk_pct,
            "equity_at_entry": float(account_state.get("equity", 100000.0)),
            "opened_at": utc_now(),
        }
        rec = ExecutionRecord(
            order_id=order_id,
            execution_request_id=req_id,
            signal_id=signal.signal_id,
            bot_id=bot_risk.bot_id,
            symbol=signal.symbol,
            side=signal.direction.value,
            volume=result.filled_volume,
            price=result.fill_price or signal.entry_price,
            stop_loss=signal.stop_loss,
            take_profit=signal.take_profit,
            status=result.status,
            environment=bot_risk.environment,
            broker_order_id=result.broker_order_id,
            broker_position_id=pos_id,
            config_version=config_version,
        )
        self._register_record(rec)
        return rec

    def close_position(self, position_id: str, environment: str = "DEMO") -> Optional[Dict[str, Any]]:
        if environment == "PAPER" or position_id in self.paper_positions:
            pos = self.paper_positions.pop(position_id, None)
            if not pos:
                return None
            spec = self.adapter.symbols.get(pos["symbol"])
            tick = self.adapter.get_tick(pos["symbol"])
            exit_price = tick.bid if pos["side"] == "BUY" else tick.ask
            diff = (exit_price - pos["entry_price"]) if pos["side"] == "BUY" else (pos["entry_price"] - exit_price)
            pnl = round((diff / spec.tick_size) * spec.tick_value * pos["volume"] - (pos["volume"] * 7.0), 2)
            return self._record_journal_entry(pos, exit_price, pnl, commission=round(pos["volume"] * 7.0, 2))

        pos = self.internal_positions.pop(position_id, None)
        closed_broker = self.adapter.close_position(position_id)
        if not pos and not closed_broker:
            return None
        base_pos = pos or closed_broker or {}
        exit_price = (closed_broker or {}).get("exit_price", base_pos.get("current_price", base_pos.get("entry_price", 1.0)))
        pnl = (closed_broker or {}).get("pnl", 0.0)
        commission = (closed_broker or {}).get("commission", 0.0)
        return self._record_journal_entry(base_pos, exit_price, pnl, commission=commission)

    def close_positions_for_bot(self, bot_id: str, symbol: str, environment: str) -> int:
        target_dict = self.paper_positions if environment == "PAPER" else self.internal_positions
        ids = [
            pid
            for pid, p in target_dict.items()
            if p.get("bot_id") == bot_id and p.get("symbol") == symbol
        ]
        for pid in ids:
            self.close_position(pid, environment=environment)
        return len(ids)

    def reconcile_broker_state(self) -> Dict[str, Any]:
        """
        Compare internal database positions vs MT5 broker positions.
        Detects missing positions, unexpected positions, volume/SL/TP mismatches.
        Never blindly overwrites internal state.
        """
        if not self.adapter.connected:
            return {
                "healthy": False,
                "status": "MT5_DISCONNECTED",
                "discrepancies": [{"type": "MT5_DISCONNECTED", "detail": "Cannot reconcile while MT5 is offline"}],
            }

        broker_positions = {p.broker_position_id: p for p in self.adapter.get_open_positions()}
        discrepancies: List[Dict[str, Any]] = []

        for pid, internal_pos in self.internal_positions.items():
            if pid not in broker_positions:
                discrepancies.append({
                    "type": "MISSING_AT_BROKER",
                    "position_id": pid,
                    "symbol": internal_pos.get("symbol"),
                    "detail": f"Position {pid} exists in internal DB but is missing in MT5 terminal",
                })
                continue

            b_pos = broker_positions[pid]
            if abs(float(internal_pos.get("volume", 0.0)) - b_pos.volume) > 1e-6:
                discrepancies.append({
                    "type": "VOLUME_MISMATCH",
                    "position_id": pid,
                    "internal_volume": internal_pos.get("volume"),
                    "broker_volume": b_pos.volume,
                })
            if internal_pos.get("stop_loss") != b_pos.stop_loss:
                discrepancies.append({
                    "type": "STOP_LOSS_MISMATCH",
                    "position_id": pid,
                    "internal_sl": internal_pos.get("stop_loss"),
                    "broker_sl": b_pos.stop_loss,
                })
            if internal_pos.get("take_profit") != b_pos.take_profit:
                discrepancies.append({
                    "type": "TAKE_PROFIT_MISMATCH",
                    "position_id": pid,
                    "internal_tp": internal_pos.get("take_profit"),
                    "broker_tp": b_pos.take_profit,
                })

        for b_pid, b_pos in broker_positions.items():
            if b_pid not in self.internal_positions:
                discrepancies.append({
                    "type": "UNEXPECTED_BROKER_POSITION",
                    "position_id": b_pid,
                    "symbol": b_pos.canonical_symbol,
                    "volume": b_pos.volume,
                    "detail": f"Broker position {b_pid} on {b_pos.canonical_symbol} not tracked in internal DB",
                })

        healthy = len(discrepancies) == 0
        log_store.log(
            "audit",
            "INFO" if healthy else "WARNING",
            "ReconciliationService",
            f"Broker reconciliation completed: {'SYNCED' if healthy else f'{len(discrepancies)} discrepancies detected'}",
            {"discrepancies": discrepancies},
        )
        return {
            "healthy": healthy,
            "status": "SYNCED" if healthy else "DISCREPANCY_DETECTED",
            "internal_count": len(self.internal_positions),
            "broker_count": len(broker_positions),
            "discrepancies": discrepancies,
            "timestamp": utc_now().isoformat(),
        }

    def recover_on_startup(self) -> Dict[str, Any]:
        """
        Startup recovery sequence:
        1. Verify MT5 connection
        2. Retrieve broker account & open positions
        3. Reconcile against internal state
        4. Block automatic bot resumption if unresolved discrepancies exist
        """
        if not self.adapter.connected:
            self.adapter.connect()
        recon = self.reconcile_broker_state()
        safe_to_resume = (
            recon["healthy"]
            and not self.risk_engine.emergency_stop_active
            and not self.risk_engine.trading_disabled_by_drawdown
        )
        return {
            "safe_to_resume": safe_to_resume,
            "reconciliation": recon,
            "emergency_stop": self.risk_engine.emergency_stop_active,
            "drawdown_locked": self.risk_engine.trading_disabled_by_drawdown,
        }

    def _register_record(self, rec: ExecutionRecord) -> None:
        self.orders[rec.order_id] = rec
        self._processed_signals[rec.signal_id] = rec
        self._processed_requests[rec.execution_request_id] = rec

    def _record_journal_entry(
        self,
        pos: Dict[str, Any],
        exit_price: float,
        pnl: float,
        commission: float = 0.0,
        swap: float = 0.0,
    ) -> Dict[str, Any]:
        now = utc_now()
        opened_at = pos.get("opened_at", now)
        duration_sec = max(1, int((now - opened_at).total_seconds())) if isinstance(opened_at, datetime) else 60
        sessions = [s.value for s in get_active_sessions(now)]
        entry_record = {
            "trade_id": f"TRD-{uuid.uuid4().hex[:8].upper()}",
            "strategy": pos.get("strategy", "Manual"),
            "bot": pos.get("bot_id", "MANUAL"),
            "config_version": pos.get("config_version", 1),
            "symbol": pos.get("symbol", "EURUSD"),
            "timeframe": pos.get("timeframe", "H1"),
            "direction": pos.get("side", "BUY"),
            "entry": pos.get("entry_price", exit_price),
            "exit": exit_price,
            "stop_loss": pos.get("stop_loss"),
            "take_profit": pos.get("take_profit"),
            "volume": pos.get("volume", 0.01),
            "pnl": pnl,
            "commission": commission,
            "swap": swap,
            "duration": duration_sec,
            "reason": pos.get("reason", "Position closed"),
            "market_session": sessions[0] if sessions else "LONDON",
            "risk_at_entry": pos.get("risk_at_entry", 0.5),
            "account_equity_at_entry": pos.get("equity_at_entry", 100000.0),
            "environment": pos.get("environment", "DEMO"),
            "timestamp": now.isoformat(),
        }
        self.trade_journal.append(entry_record)
        return entry_record
