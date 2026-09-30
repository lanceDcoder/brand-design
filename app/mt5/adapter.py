"""MetaTrader 5 (MT5) Adapter isolating broker APIs and providing deterministic simulation."""
from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from app.config import OrderState
from app.mt5.symbols import SymbolRegistry, SymbolSpec
from app.utils.logging import log_store
from app.utils.time import utc_now

try:
    import MetaTrader5 as mt5_native  # type: ignore
    HAS_NATIVE_MT5 = True
except ImportError:
    mt5_native = None
    HAS_NATIVE_MT5 = False


@dataclass
class NormalizedTick:
    canonical_symbol: str
    broker_symbol: str
    bid: float
    ask: float
    mid: float
    spread_price: float
    spread_pips: float
    timestamp: datetime
    volume: float = 100.0


@dataclass
class NormalizedCandle:
    canonical_symbol: str
    timeframe: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 1000.0
    spread_pips: float = 1.2


@dataclass
class NormalizedAccountInfo:
    broker: str
    account_number: str
    environment: str
    currency: str
    balance: float
    equity: float
    margin: float
    free_margin: float
    margin_level_pct: float
    leverage: int = 100
    connected: bool = True


@dataclass
class NormalizedBrokerPosition:
    broker_position_id: str
    canonical_symbol: str
    broker_symbol: str
    side: str  # BUY | SELL
    volume: float
    entry_price: float
    current_price: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    unrealized_pnl: float
    swap: float = 0.0
    commission: float = 0.0
    opened_at: datetime = field(default_factory=utc_now)
    bot_id: Optional[str] = None


@dataclass
class NormalizedBrokerOrder:
    broker_order_id: str
    canonical_symbol: str
    broker_symbol: str
    side: str
    order_type: str
    volume: float
    price: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    status: OrderState
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class NormalizedOrderResult:
    success: bool
    status: OrderState
    broker_order_id: Optional[str]
    broker_position_id: Optional[str]
    fill_price: Optional[float]
    filled_volume: float
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class MT5Adapter:
    """
    Dedicated MT5 Adapter.
    Normalizes all responses into internal domain objects and never leaks MT5 structures.
    Supports native MetaTrader5 connection on Windows or full MT5 simulation terminal mode.
    """

    def __init__(
        self,
        symbol_registry: Optional[SymbolRegistry] = None,
        environment: str = "DEMO",
        initial_balance: float = 100000.0,
    ) -> None:
        self.symbols = symbol_registry or SymbolRegistry()
        self.environment = environment
        self.connected: bool = False
        self.simulation_mode: bool = not HAS_NATIVE_MT5
        self.account_number: str = "10049281"
        self.broker_name: str = "MetaQuotes-MT5-Demo" if environment != "LIVE" else "MetaQuotes-MT5-Live"
        self.balance: float = initial_balance
        self.equity: float = initial_balance
        self.margin: float = 0.0
        self.free_margin: float = initial_balance
        self.leverage: int = 100

        self._tick_overrides: Dict[str, NormalizedTick] = {}
        self._positions: Dict[str, NormalizedBrokerPosition] = {}
        self._pending_orders: Dict[str, NormalizedBrokerOrder] = {}
        self._order_history: List[NormalizedBrokerOrder] = []
        self._trade_history: List[Dict[str, Any]] = []
        self._reject_next_order_reason: Optional[str] = None

    def connect(self) -> bool:
        if HAS_NATIVE_MT5 and not self.simulation_mode:
            if mt5_native.initialize():
                self.connected = True
                log_store.log("MT5", "INFO", "MT5Adapter", "Connected to native MT5 terminal")
                return True
        self.simulation_mode = True
        self.connected = True
        log_store.log(
            "MT5",
            "INFO",
            "MT5Adapter",
            "Connected to MT5 Adapter (Simulation/Normalized Bridge active)",
            {"environment": self.environment},
        )
        return True

    def disconnect(self) -> None:
        if HAS_NATIVE_MT5 and not self.simulation_mode:
            mt5_native.shutdown()
        self.connected = False
        log_store.log("MT5", "WARNING", "MT5Adapter", "Disconnected from MT5 terminal")

    def reconnect(self) -> bool:
        self.disconnect()
        return self.connect()

    def set_reject_next_order(self, reason: Optional[str]) -> None:
        """Testing hook to simulate broker rejection."""
        self._reject_next_order_reason = reason

    def get_account_info(self) -> NormalizedAccountInfo:
        if not self.connected:
            raise ConnectionError("MT5 terminal is not connected")
        self._recalculate_account_metrics()
        margin_level = (self.equity / self.margin * 100.0) if self.margin > 0 else 0.0
        return NormalizedAccountInfo(
            broker=self.broker_name,
            account_number=self.account_number,
            environment=self.environment,
            currency="USD",
            balance=round(self.balance, 2),
            equity=round(self.equity, 2),
            margin=round(self.margin, 2),
            free_margin=round(self.free_margin, 2),
            margin_level_pct=round(margin_level, 2),
            leverage=self.leverage,
            connected=self.connected,
        )

    def get_symbol_info(self, symbol: str) -> SymbolSpec:
        if not self.connected:
            raise ConnectionError("MT5 terminal is not connected")
        return self.symbols.get(symbol)

    def set_simulated_tick(
        self,
        symbol: str,
        bid: float,
        spread_pips: float = 1.2,
        timestamp: Optional[datetime] = None,
    ) -> NormalizedTick:
        spec = self.symbols.get(symbol)
        spread_price = round(spread_pips * spec.pip_size, spec.digits)
        ask = round(bid + spread_price, spec.digits)
        mid = round((bid + ask) / 2.0, spec.digits)
        tick = NormalizedTick(
            canonical_symbol=spec.canonical_symbol,
            broker_symbol=spec.broker_symbol,
            bid=round(bid, spec.digits),
            ask=ask,
            mid=mid,
            spread_price=spread_price,
            spread_pips=round(spread_pips, 2),
            timestamp=timestamp or utc_now(),
        )
        self._tick_overrides[spec.canonical_symbol] = tick
        self._recalculate_account_metrics()
        return tick

    def get_tick(self, symbol: str) -> NormalizedTick:
        if not self.connected:
            raise ConnectionError("MT5 terminal is not connected")
        spec = self.symbols.get(symbol)
        if spec.canonical_symbol in self._tick_overrides:
            return self._tick_overrides[spec.canonical_symbol]
        return self.set_simulated_tick(spec.canonical_symbol, spec.default_price, spread_pips=1.1)

    def get_candles(
        self, symbol: str, timeframe: str = "H1", count: int = 100
    ) -> List[NormalizedCandle]:
        if not self.connected:
            raise ConnectionError("MT5 terminal is not connected")
        spec = self.symbols.get(symbol)
        tf_minutes = {
            "M1": 1,
            "M5": 5,
            "M15": 15,
            "M30": 30,
            "H1": 60,
            "H4": 240,
            "D1": 1440,
        }.get(timeframe.upper(), 60)

        now = utc_now().replace(second=0, microsecond=0)
        base_price = spec.default_price
        pip = spec.pip_size
        candles: List[NormalizedCandle] = []
        price = base_price - (25 * pip)

        for i in range(count):
            ts = now - timedelta(minutes=tf_minutes * (count - i))
            wave = math.sin(i / 6.0) * 8.0 * pip + (i * 0.4 * pip)
            open_p = round(price, spec.digits)
            close_p = round(base_price + wave, spec.digits)
            high_p = round(max(open_p, close_p) + 4.0 * pip, spec.digits)
            low_p = round(min(open_p, close_p) - 3.5 * pip, spec.digits)
            candles.append(
                NormalizedCandle(
                    canonical_symbol=spec.canonical_symbol,
                    timeframe=timeframe.upper(),
                    timestamp=ts,
                    open=open_p,
                    high=high_p,
                    low=low_p,
                    close=close_p,
                    volume=1000.0 + (i % 7) * 150.0,
                    spread_pips=1.1,
                )
            )
            price = close_p
        return candles

    def submit_order(
        self,
        symbol: str,
        side: str,
        volume: float,
        order_type: str = "MARKET",
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        bot_id: Optional[str] = None,
    ) -> NormalizedOrderResult:
        if not self.connected:
            return NormalizedOrderResult(
                success=False,
                status=OrderState.FAILED,
                broker_order_id=None,
                broker_position_id=None,
                fill_price=None,
                filled_volume=0.0,
                error_code="MT5_DISCONNECTED",
                error_message="MT5 terminal is not connected",
            )

        if self._reject_next_order_reason:
            reason = self._reject_next_order_reason
            self._reject_next_order_reason = None
            return NormalizedOrderResult(
                success=False,
                status=OrderState.REJECTED,
                broker_order_id=None,
                broker_position_id=None,
                fill_price=None,
                filled_volume=0.0,
                error_code="BROKER_REJECTED",
                error_message=reason,
            )

        spec = self.symbols.get(symbol)
        tick = self.get_tick(spec.canonical_symbol)
        side_u = side.upper()
        exec_price = price or (tick.ask if side_u == "BUY" else tick.bid)

        broker_order_id = f"MT5-ORD-{uuid.uuid4().hex[:8].upper()}"

        if order_type.upper() != "MARKET":
            pending = NormalizedBrokerOrder(
                broker_order_id=broker_order_id,
                canonical_symbol=spec.canonical_symbol,
                broker_symbol=spec.broker_symbol,
                side=side_u,
                order_type=order_type.upper(),
                volume=volume,
                price=exec_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                status=OrderState.ACCEPTED,
            )
            self._pending_orders[broker_order_id] = pending
            self._order_history.append(pending)
            return NormalizedOrderResult(
                success=True,
                status=OrderState.ACCEPTED,
                broker_order_id=broker_order_id,
                broker_position_id=None,
                fill_price=exec_price,
                filled_volume=0.0,
            )

        broker_pos_id = f"MT5-POS-{uuid.uuid4().hex[:8].upper()}"
        pos = NormalizedBrokerPosition(
            broker_position_id=broker_pos_id,
            canonical_symbol=spec.canonical_symbol,
            broker_symbol=spec.broker_symbol,
            side=side_u,
            volume=volume,
            entry_price=exec_price,
            current_price=tick.bid if side_u == "BUY" else tick.ask,
            stop_loss=stop_loss,
            take_profit=take_profit,
            unrealized_pnl=0.0,
            commission=round(volume * 7.0, 2),
            bot_id=bot_id,
        )
        self._positions[broker_pos_id] = pos
        filled_order = NormalizedBrokerOrder(
            broker_order_id=broker_order_id,
            canonical_symbol=spec.canonical_symbol,
            broker_symbol=spec.broker_symbol,
            side=side_u,
            order_type="MARKET",
            volume=volume,
            price=exec_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            status=OrderState.FILLED,
        )
        self._order_history.append(filled_order)
        self._recalculate_account_metrics()

        return NormalizedOrderResult(
            success=True,
            status=OrderState.FILLED,
            broker_order_id=broker_order_id,
            broker_position_id=broker_pos_id,
            fill_price=exec_price,
            filled_volume=volume,
        )

    def modify_position(
        self,
        broker_position_id: str,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> bool:
        if not self.connected or broker_position_id not in self._positions:
            return False
        pos = self._positions[broker_position_id]
        if stop_loss is not None:
            pos.stop_loss = stop_loss
        if take_profit is not None:
            pos.take_profit = take_profit
        return True

    def cancel_order(self, broker_order_id: str) -> bool:
        if not self.connected or broker_order_id not in self._pending_orders:
            return False
        order = self._pending_orders.pop(broker_order_id)
        order.status = OrderState.CANCELLED
        return True

    def close_position(self, broker_position_id: str) -> Optional[Dict[str, Any]]:
        if not self.connected or broker_position_id not in self._positions:
            return None
        pos = self._positions.pop(broker_position_id)
        spec = self.symbols.get(pos.canonical_symbol)
        tick = self.get_tick(pos.canonical_symbol)
        exit_price = tick.bid if pos.side == "BUY" else tick.ask
        price_diff = (exit_price - pos.entry_price) if pos.side == "BUY" else (pos.entry_price - exit_price)
        ticks = price_diff / spec.tick_size
        gross_pnl = ticks * spec.tick_value * pos.volume
        net_pnl = round(gross_pnl - pos.commission + pos.swap, 2)
        self.balance = round(self.balance + net_pnl, 2)
        self._recalculate_account_metrics()

        closed_trade = {
            "broker_position_id": broker_position_id,
            "symbol": pos.canonical_symbol,
            "side": pos.side,
            "volume": pos.volume,
            "entry_price": pos.entry_price,
            "exit_price": exit_price,
            "pnl": net_pnl,
            "commission": pos.commission,
            "swap": pos.swap,
            "closed_at": utc_now(),
        }
        self._trade_history.append(closed_trade)
        return closed_trade

    def get_open_positions(self) -> List[NormalizedBrokerPosition]:
        if not self.connected:
            raise ConnectionError("MT5 terminal is not connected")
        self._recalculate_account_metrics()
        return list(self._positions.values())

    def get_pending_orders(self) -> List[NormalizedBrokerOrder]:
        if not self.connected:
            raise ConnectionError("MT5 terminal is not connected")
        return list(self._pending_orders.values())

    def get_order_history(self) -> List[NormalizedBrokerOrder]:
        return list(self._order_history)

    def get_trade_history(self) -> List[Dict[str, Any]]:
        return list(self._trade_history)

    def _recalculate_account_metrics(self) -> None:
        unrealized = 0.0
        used_margin = 0.0
        for pos in self._positions.values():
            spec = self.symbols.get(pos.canonical_symbol)
            tick = self._tick_overrides.get(pos.canonical_symbol)
            if tick:
                pos.current_price = tick.bid if pos.side == "BUY" else tick.ask
            price_diff = (
                (pos.current_price - pos.entry_price)
                if pos.side == "BUY"
                else (pos.entry_price - pos.current_price)
            )
            ticks = price_diff / spec.tick_size
            pos.unrealized_pnl = round(ticks * spec.tick_value * pos.volume, 2)
            unrealized += pos.unrealized_pnl
            used_margin += (pos.volume * spec.contract_size) / self.leverage

        self.margin = round(used_margin, 2)
        self.equity = round(self.balance + unrealized, 2)
        self.free_margin = round(self.equity - self.margin, 2)
