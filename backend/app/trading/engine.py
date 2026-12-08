"""Orchestrate strategy signals, risk checks, and Deriv demo execution.

The current local deployment hosts one engine in the FastAPI process.
"""
import asyncio
import hashlib
import logging
import math
import secrets
import time
import uuid
from typing import Optional, Dict, Callable, List
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from cryptography.fernet import Fernet

from app.core.config import settings
from app.models.models import (
    Order, OrderStatus, Contract, BrokerAccount, GridConfiguration,
    AuditLog, AuditAction, DailyTradingState, User, AccountMode
)
from app.trading.broker import DerivClient
from app.trading.strategy import (
    BOOM_SYMBOL,
    BOOM_STRATEGY_KEY,
    TIMEFRAME_SECONDS,
    Boom1000BreakoutStrategy,
    get_strategy_name,
)
from app.trading.risk import RiskEngine
from app.trading.recovery import validate_recovered_contract

logger = logging.getLogger(__name__)


class TradingEngine:
    """
    Core trading engine that coordinates all components.
    
    Flow:
    1. Completed BOOM1000 timeframe bar received → Strategy.on_completed_bar()
    2. Signal generated → RiskEngine.pre_order_check()
    3. Risk approved → DerivClient.buy_contract()
    4. Multiplier contract tracked → Order + Contract records
    5. Settlement received → RiskEngine.record_settlement()
    """
    
    def __init__(self, account_id: Optional[int], db_session_factory: async_sessionmaker):
        self.account_id = account_id
        self.db_factory = db_session_factory
        
        # Components (initialized in start())
        self.broker: Optional[DerivClient] = None
        self.strategy: Optional[object] = None
        self.strategies: Dict[str, object] = {}
        self.strategy_key = BOOM_STRATEGY_KEY
        self._strategy_configs: Dict[str, GridConfiguration] = {}
        self._symbol_metadata: Dict[str, Dict] = {}
        self.risk_engine: Optional[RiskEngine] = None
        
        # State
        self.is_running = False
        self.is_trading_active = False  # Controlled by user via dashboard
        self._pending_orders: Dict[str, Order] = {}  # correlation_id → Order
        
        # Live tick aggregation for the strategy's three bar intervals.
        self._tick_count = 0
        self._forming_bars: Dict[int, Dict] = {}
        self._tick_lock = asyncio.Lock()
        self._execution_lock = asyncio.Lock()
        self._settlement_locks: Dict[int, asyncio.Lock] = {}
        self._external_account_id: Optional[str] = None
    
    async def start(
        self,
        api_token: str,
        deriv_account_id: str,
    ):
        """
        Start the trading engine.
        
        Correction #6: Must complete reconciliation before enabling trading.
        """
        logger.info(f"Starting trading engine for account {self.account_id}")
        
        # 1. Connect to Deriv
        self.broker = DerivClient()
        connected = await self.broker.connect(api_token, deriv_account_id)
        if not connected:
            raise RuntimeError("Failed to connect to Deriv API")
        self._external_account_id = deriv_account_id
        await self.broker.validate_boom1000_market()
        # Establish current balance and positions before initializing daily risk.
        await self.broker.reconcile()
        # Validate both contract directions and broker-managed exits before any
        # automatic entry can be enabled. Proposals are quotes only; no buy is sent.
        for contract_type in ("MULTUP", "MULTDOWN"):
            await self.broker.get_proposal(
                contract_type=contract_type,
                symbol=BOOM_SYMBOL,
                stake=settings.BOOM_DEFAULT_STAKE,
                multiplier=settings.BOOM_MULTIPLIER,
                stop_loss=settings.BOOM_STOP_LOSS_USD,
                take_profit=settings.BOOM_TAKE_PROFIT_USD,
            )
        
        async with self.db_factory() as db:
            account = await self._ensure_local_account(db, api_token, deriv_account_id)
            self.account_id = account.id
            self.risk_engine = RiskEngine(self.account_id)
            await self.risk_engine.initialize_daily_state(
                db, self.broker.balance or 0
            )
            grid_configs = await self._load_grid_configs(db)
            boom_config = next((config for config in grid_configs if config.symbol == BOOM_SYMBOL), None)
            if boom_config is None:
                boom_config = GridConfiguration(
                    account_id=self.account_id,
                    symbol=BOOM_SYMBOL,
                    is_active=True,
                    levels_per_side=0,
                    spacing_pips=0,
                    contract_duration=0,
                    stake_per_contract=settings.BOOM_DEFAULT_STAKE,
                    strategy_key=BOOM_STRATEGY_KEY,
                    trade_above=True,
                    trade_below=True,
                )
                db.add(boom_config)
                grid_configs.append(boom_config)
            for config in grid_configs:
                config.is_active = config.symbol == BOOM_SYMBOL
                if config.symbol == BOOM_SYMBOL:
                    config.strategy_key = BOOM_STRATEGY_KEY
                    config.contract_duration = 0
                    config.stake_per_contract = settings.BOOM_DEFAULT_STAKE
            await db.commit()

        self.strategy_key = BOOM_STRATEGY_KEY
        self._strategy_configs = {BOOM_SYMBOL: boom_config}
        self.strategy = Boom1000BreakoutStrategy(
            symbol=BOOM_SYMBOL,
            stake=boom_config.stake_per_contract,
            multiplier=settings.BOOM_MULTIPLIER,
            stop_loss=settings.BOOM_STOP_LOSS_USD,
            take_profit=settings.BOOM_TAKE_PROFIT_USD,
            lookback_bars=settings.BOOM_BREAKOUT_LOOKBACK,
            atr_buffer=settings.BOOM_BREAKOUT_ATR_BUFFER,
        )
        self.strategies = {BOOM_SYMBOL: self.strategy}
        self._forming_bars = {}
        self._tick_count = 0

        now = time.time()
        for timeframe, granularity in TIMEFRAME_SECONDS.items():
            history = await self.broker.get_candles(BOOM_SYMBOL, granularity=granularity, count=1000)
            closed_history = self._closed_candles(history, granularity, now)
            if not closed_history:
                raise RuntimeError(
                    f"Deriv did not provide completed {timeframe} BOOM1000 history; trading remains disabled"
                )
            self.strategy.seed_bars(timeframe, closed_history)

        first_tick = await self.broker.subscribe_ticks(BOOM_SYMBOL, self._on_tick)
        if first_tick:
            await self._on_tick(first_tick)
        await self.broker.subscribe_balance(self._on_balance_update)
        self.broker.set_reconnect_handler(self.reconcile_after_reconnect)
        recon = await self.broker.reconcile()
        await self._reconcile_database(recon)
        for contract in recon.get("open_contracts", []):
            contract_id = contract.get("contract_id")
            if contract_id:
                await self.broker.subscribe_contract(int(contract_id), self._on_contract_update)
        await self._recover_missing_contracts(recon.get("open_contracts", []))
        
        self.is_running = True
        if self.broker.is_reconciled:
            if not await self.enable_trading(True):
                raise RuntimeError("Trading could not be activated after reconciliation")
        else:
            self.is_trading_active = False
            logger.warning("Bot connected, but trading is blocked pending ambiguous-order recovery")
        
        # Log audit event
        async with self.db_factory() as db:
            await self._log_audit(
                db,
                AuditAction.BOT_STARTED,
                "Trading engine started on BOOM1000 with the confirmed breakout strategy",
            )
        
        logger.info(
            "Trading engine monitoring %s with live ticks",
            BOOM_SYMBOL,
        )
    
    async def stop(self, preserve_activation: bool = False):
        """Graceful shutdown."""
        self.is_running = False
        self.is_trading_active = False
        
        if self.broker:
            await self.broker.disconnect()
        
        async with self.db_factory() as db:
            if not preserve_activation:
                account = await self._get_account(db)
                if account:
                    account.is_trading_enabled = False
                    await db.commit()
            await self._log_audit(db, AuditAction.BOT_STOPPED, "Trading engine stopped")
        
        logger.info("Trading engine stopped")
    
    async def enable_trading(self, enabled: bool = True):
        """Enable or disable trading (separate from engine running state)."""
        if not self.broker or (enabled and not self.broker.is_reconciled):
            logger.error("Cannot enable trading: not reconciled")
            return False

        # Close the in-memory entry gate immediately, then wait for the current
        # serialized execution to finish before reporting that pause completed.
        if not enabled:
            self.is_trading_active = False

        async with self._execution_lock:
            async with self.db_factory() as db:
                account = await self._get_account(db)
                if not account:
                    return False
                account.is_trading_enabled = enabled
                await db.commit()

                action = AuditAction.BOT_RESUMED if enabled else AuditAction.BOT_PAUSED
                await self._log_audit(db, action, f"Trading {'enabled' if enabled else 'disabled'}")
            self.is_trading_active = enabled
        
        logger.info(f"Trading {'enabled' if enabled else 'disabled'}")
        return True

    async def resolve_unknown_order(
        self,
        order_id: int,
        contract_id: Optional[int] = None,
        confirmed_not_executed: bool = False,
    ) -> Dict:
        """Resolve one ambiguous submission after explicit operator review."""
        if not self.broker or not self.broker.is_connected or not self.is_running:
            raise RuntimeError("Connect and start the demo bot before resolving orders")
        if bool(contract_id) == bool(confirmed_not_executed):
            raise ValueError("Provide either a Deriv contract ID or confirm no purchase occurred")

        contract_details = None
        async with self._execution_lock:
            async with self.db_factory() as db:
                order = await db.scalar(
                    select(Order).where(
                        Order.id == order_id,
                        Order.account_id == self.account_id,
                        Order.status.in_([
                            OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.UNKNOWN
                        ]),
                    )
                )
                if not order or order.deriv_contract_id:
                    raise ValueError("This order is not awaiting resolution")

                if contract_id is not None:
                    contract_details = await self.broker.get_contract_details(contract_id)
                    validate_recovered_contract(order, contract_details, contract_id)
                    existing = await db.scalar(
                        select(Contract).where(Contract.deriv_contract_id == contract_id)
                    )
                    if existing and existing.order_id not in (None, order.id):
                        raise ValueError("That Deriv contract is already linked to another order")

                    contract_status = str(contract_details.get("status") or "").lower()
                    closed = bool(
                        contract_details.get("is_sold")
                        or contract_details.get("is_expired")
                        or contract_status in {"sold", "won", "lost", "expired"}
                    )
                    status = contract_status or ("closed" if closed else "open")
                    order.deriv_contract_id = contract_id
                    order.buy_price = float(contract_details["buy_price"])
                    order.status = OrderStatus.CONFIRMED
                    order.confirmed_at = datetime.now(timezone.utc)
                    if not existing:
                        db.add(Contract(
                            account_id=self.account_id,
                            order_id=order.id,
                            deriv_contract_id=contract_id,
                            symbol=order.symbol,
                            contract_type=order.contract_type,
                            stake=order.stake,
                            buy_price=order.buy_price,
                            is_open=not closed,
                            status=status,
                            opened_at=datetime.fromtimestamp(
                                float(contract_details["date_start"]), timezone.utc
                            ),
                            closed_at=datetime.now(timezone.utc) if closed else None,
                            payout=float(contract_details["payout"])
                            if contract_details.get("payout") is not None else None,
                            profit=float(contract_details["profit"])
                            if contract_details.get("profit") is not None else None,
                        ))
                    else:
                        existing.order_id = order.id
                        existing.is_open = not closed
                        existing.status = status
                else:
                    order.status = OrderStatus.REJECTED
                    order.error_message = "Operator confirmed in Deriv account history that no buy executed"
                    await self.risk_engine.release_reservation(order.stake)

                await self._log_audit(
                    db,
                    AuditAction.MANUAL_TRADE,
                    (f"Resolved ambiguous order {order.correlation_id} as contract {contract_id}"
                     if contract_id else
                     f"Resolved ambiguous order {order.correlation_id} as not executed after statement review"),
                )

            if contract_id is not None and not closed:
                await self.broker.subscribe_contract(contract_id, self._on_contract_update)
            elif contract_id is not None:
                await self._handle_settlement(contract_details)

            async with self.db_factory() as db:
                unresolved = await db.scalar(
                    select(func.count(Order.id)).where(
                        Order.account_id == self.account_id,
                        Order.status.in_([
                            OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.UNKNOWN
                        ]),
                        Order.deriv_contract_id.is_(None),
                    )
                ) or 0
                account = await self._get_account(db)
                activation_requested = bool(account and account.is_trading_enabled)

            self.broker.is_reconciled = unresolved == 0
            if self.broker.is_reconciled and activation_requested:
                await self.enable_trading(True)

        return {"resolved": True, "remaining_unresolved": int(unresolved),
                "trading_active": bool(self.is_trading_active and self.broker.is_reconciled)}
    
    # ── Tick Processing ──────────────────────────────────────────────────
    
    @staticmethod
    def _normalize_bar(bar: Dict) -> Optional[Dict]:
        try:
            item = {
                "epoch": int(float(bar["epoch"])),
                "open": float(bar["open"]),
                "high": float(bar["high"]),
                "low": float(bar["low"]),
                "close": float(bar["close"]),
            }
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
        values = (item["open"], item["high"], item["low"], item["close"])
        if (
            item["epoch"] < 0
            or not all(math.isfinite(value) for value in values)
            or min(values) <= 0
            or item["high"] < max(item["open"], item["close"])
            or item["low"] > min(item["open"], item["close"])
        ):
            return None
        return item

    @staticmethod
    def _closed_candles(candles: List[Dict], granularity: int, now: Optional[float] = None) -> List[Dict]:
        current_time = time.time() if now is None else now
        normalized = {}
        for candle in candles:
            item = TradingEngine._normalize_bar(candle)
            if item is not None and item["epoch"] + granularity <= current_time:
                normalized[item["epoch"]] = item
        return [normalized[epoch] for epoch in sorted(normalized)]

    async def _on_tick(self, tick: Dict):
        """Aggregate the sole live BOOM1000 tick stream into closed timeframe bars."""
        if not self.broker or not self.strategy:
            return
        symbol = tick.get("underlying") or tick.get("symbol") or BOOM_SYMBOL
        if symbol != BOOM_SYMBOL:
            logger.error("Ignored tick for unsupported symbol %s", symbol)
            return
        try:
            epoch = int(float(tick["epoch"]))
            quote = float(tick["quote"])
        except (KeyError, TypeError, ValueError, OverflowError):
            return
        if epoch < 0 or not math.isfinite(quote) or quote <= 0:
            return

        async with self._tick_lock:
            self._tick_count += 1
            # Complete large intervals first, so a boundary tick updates 4h/1h
            # trend state before a simultaneous 15m breakout is evaluated.
            for timeframe, granularity in sorted(
                TIMEFRAME_SECONDS.items(), key=lambda item: item[1], reverse=True
            ):
                bucket_epoch = epoch - (epoch % granularity)
                current = self._forming_bars.get(granularity)
                if current is None:
                    self._forming_bars[granularity] = {
                        "epoch": bucket_epoch,
                        "open": quote,
                        "high": quote,
                        "low": quote,
                        "close": quote,
                        "_partial": True,
                    }
                    continue
                if bucket_epoch < current["epoch"]:
                    continue
                if bucket_epoch == current["epoch"]:
                    current["high"] = max(current["high"], quote)
                    current["low"] = min(current["low"], quote)
                    current["close"] = quote
                    continue

                completed = current
                self._forming_bars[granularity] = {
                    "epoch": bucket_epoch,
                    "open": quote,
                    "high": quote,
                    "low": quote,
                    "close": quote,
                    "_partial": False,
                }
                if completed.pop("_partial", False):
                    continue
                signal = self.strategy.on_completed_bar(timeframe, completed)
                if signal and self.is_running and self.is_trading_active and self.broker.is_reconciled:
                    asyncio.create_task(self._execute_signal(signal))

    async def _execute_signal(self, signal: Dict):
        # Serialize risk check + reservation + submission within this single worker.
        try:
            async with self._execution_lock:
                await self._execute_signal_locked(signal)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "Strategy signal %s failed during order processing; no automatic retry",
                signal.get("signal_id", "unknown"),
            )

    async def _execute_signal_locked(self, signal: Dict):
        """
        Execute a strategy signal through the full pipeline:
        Risk check → Order creation → Broker submission → Tracking
        """
        correlation_id = f"order-{uuid.uuid4().hex[:12]}"
        order: Optional[Order] = None
        reservation_created = False
        try:
            if not self.is_trading_active:
                logger.info("Discarded queued signal %s because trading is paused", signal.get("signal_id"))
                return
            if (
                signal.get("symbol") != BOOM_SYMBOL
                or signal.get("contract_type") not in {"MULTUP", "MULTDOWN"}
            ):
                logger.error("Rejected signal outside the configured BOOM1000 multiplier market")
                return
            async with self.db_factory() as db:
                # 1. Risk check (correction #4: hard limits)
                check_result = await self.risk_engine.pre_order_check(
                    db,
                    signal["stake"],
                    signal["symbol"],
                )

                if not check_result.approved:
                    logger.warning(f"Signal rejected by risk engine: {check_result.reason}")
                    return

                reservation_created = True
                # 2. Create order record (correction #3: persistent state)
                order = Order(
                    account_id=self.account_id,
                    correlation_id=correlation_id,
                    signal_id=signal["signal_id"],
                    symbol=signal["symbol"],
                    contract_type=signal["contract_type"],
                    stake=signal["stake"],
                    duration=0,
                    duration_unit="open",
                    grid_level=signal.get("grid_level"),
                    grid_direction=None,
                    status=OrderStatus.PENDING,
                    submission_attempts=0
                )
                db.add(order)
                await db.commit()
                await db.refresh(order)

                self._pending_orders[correlation_id] = order
                logger.info(
                    "Persisted pending order for %s signal %s",
                    signal.get("strategy_key", self.strategy_key), signal["signal_id"],
                )
        finally:
            # Transfer exposure from the in-memory reservation to the durable order,
            # or release it if persistence failed before the broker was called.
            if reservation_created:
                await self.risk_engine.release_reservation(signal["stake"])

        if order is None:
            return
        # 3. Execute through broker
        await self._submit_order(order, correlation_id)
    
    async def _submit_order(self, order: Order, correlation_id: str):
        """Submit order to broker with retry logic for unknown outcomes."""
        async with self.db_factory() as db:
            # Reload order
            result = await db.execute(
                select(Order).where(Order.id == order.id)
            )
            order = result.scalar_one()
            
            order.status = OrderStatus.SUBMITTED
            order.submitted_at = datetime.now(timezone.utc)
            order.submission_attempts += 1
            await db.commit()
            
            try:
                # Submit to broker
                result = await self.broker.buy_contract(
                    contract_type=order.contract_type,
                    symbol=order.symbol,
                    stake=order.stake,
                    correlation_id=correlation_id,
                    multiplier=settings.BOOM_MULTIPLIER,
                    stop_loss=settings.BOOM_STOP_LOSS_USD,
                    take_profit=settings.BOOM_TAKE_PROFIT_USD,
                )
                
                status = result.get("status")
                
                if status == "confirmed":
                    order.status = OrderStatus.CONFIRMED
                    order.deriv_contract_id = result.get("contract_id")
                    order.buy_price = result.get("buy_price")
                    order.confirmed_at = datetime.now(timezone.utc)
                    
                    # Create contract record
                    contract = Contract(
                        account_id=self.account_id,
                        order_id=order.id,
                        deriv_contract_id=result["contract_id"],
                        symbol=order.symbol,
                        contract_type=order.contract_type,
                        stake=order.stake,
                        buy_price=result.get("buy_price")
                    )
                    db.add(contract)
                    await db.commit()
                    try:
                        await self.broker.subscribe_contract(
                            int(result["contract_id"]), self._on_contract_update
                        )
                    except Exception:
                        # The confirmed order stays durable; reconnect reconciliation
                        # will restore its contract subscription.
                        logger.exception("Could not subscribe to contract settlement updates")
                    
                    logger.info(f"Order confirmed: contract_id={result['contract_id']}")
                
                elif status == "duplicate":
                    # Already submitted - don't retry
                    order.status = OrderStatus.CANCELLED
                    order.error_message = "Duplicate submission prevented"
                    await self.risk_engine.release_reservation(order.stake)
                    logger.warning(f"Duplicate order blocked: {correlation_id}")
                
                elif status == "rejected":
                    order.status = OrderStatus.REJECTED
                    order.error_message = result.get("error", "Unknown rejection")
                    await self.risk_engine.release_reservation(order.stake)
                    logger.warning(f"Order rejected: {result.get('error')}")
                
                elif status == "unknown":
                    # Correction #3: Don't retry blindly
                    order.status = OrderStatus.UNKNOWN
                    order.error_message = result.get("error", "Submission outcome unknown")
                    logger.error(
                        f"Order outcome UNKNOWN: {correlation_id}. "
                        f"Reconciliation required before retry."
                    )
                    # Keep the reservation - will be resolved during reconciliation
                
                await db.commit()
                
            except Exception as e:
                order.status = OrderStatus.FAILED
                order.error_message = str(e)
                await self.risk_engine.release_reservation(order.stake)
                await db.commit()
                logger.error(f"Order submission failed: {e}")
    
    # ── Contract Lifecycle ───────────────────────────────────────────────
    
    async def _on_contract_update(self, contract_data: Dict):
        """
        Handle contract update from proposal_open_contract subscription.
        Records settlement when contracts close.
        """
        contract_id = contract_data.get("contract_id")
        if not contract_id:
            return
        
        status = str(contract_data.get("status", "")).lower()
        is_sold = contract_data.get("is_sold", False) or status == "sold"
        is_expired = contract_data.get("is_expired", False) or status in {
            "won", "lost", "expired"
        }
        
        if is_sold or is_expired:
            # A subscription's initial response and subsequent update can both
            # report settlement. Serialize by contract to make this idempotent.
            try:
                settled_contract_id = int(contract_id)
            except (TypeError, ValueError):
                return
            lock = self._settlement_locks.setdefault(
                settled_contract_id, asyncio.Lock()
            )
            async with lock:
                settled = await self._handle_settlement(contract_data)
                if settled:
                    try:
                        if self.broker:
                            await self.broker.forget_contract(settled_contract_id)
                    finally:
                        self._settlement_locks.pop(settled_contract_id, None)
    
    async def _handle_settlement(self, contract_data: Dict) -> bool:
        """Process contract settlement and update all records."""
        contract_id = contract_data.get("contract_id")
        status = str(contract_data.get("status", "")).lower()
        payout_value = contract_data.get("payout")
        profit_value = contract_data.get("profit")
        
        async with self.db_factory() as db:
            # Find the order
            result = await db.execute(
                select(Order).where(Order.deriv_contract_id == contract_id)
            )
            order = result.scalar_one_or_none()
            
            if not order:
                external = await db.scalar(
                    select(Contract).where(Contract.deriv_contract_id == contract_id)
                )
                if external and external.is_open:
                    external.is_open = False
                    external.status = status or "closed"
                    external.payout = float(payout_value) if payout_value is not None else None
                    external.profit = float(profit_value) if profit_value is not None else None
                    external.closed_at = datetime.now(timezone.utc)
                    await db.commit()
                    logger.info("Reconciled external contract settlement: %s", contract_id)
                    return True
                logger.warning(f"Settlement for unknown contract: {contract_id}")
                return True
            if order.settled_at:
                return True
            
            # Update order
            payout = float(payout_value) if payout_value is not None else None
            profit = (float(profit_value) if profit_value is not None else
                      (payout - order.stake if payout is not None else -order.stake))
            order.status = (OrderStatus.SOLD if status == "sold" else
                            OrderStatus.WON if profit > 0 else OrderStatus.LOST)
            order.settled_at = datetime.now(timezone.utc)
            order.payout = payout
            order.profit = profit
            raw_buy_price = contract_data.get("buy_price")
            if raw_buy_price is not None:
                normalized_buy_price = float(raw_buy_price)
                if not math.isfinite(normalized_buy_price):
                    raise ValueError("Deriv returned a non-finite contract buy price")
                order.buy_price = normalized_buy_price
            
            # Update contract record
            result = await db.execute(
                select(Contract).where(Contract.deriv_contract_id == contract_id)
            )
            contract = result.scalar_one_or_none()
            if contract:
                contract.is_open = False
                contract.status = status
                contract.payout = payout
                contract.profit = order.profit
                contract.closed_at = datetime.now(timezone.utc)
                contract.exit_tick = contract_data.get("exit_tick")
            
            # Release exposure reservation
            await self.risk_engine.release_reservation(order.stake)
            
            # Record settlement in risk engine
            await self.risk_engine.record_settlement(db, order.profit, order.stake)
            account = await self._get_account(db)
            if account and (account.circuit_breaker_tripped or not account.is_trading_enabled):
                self.is_trading_active = False
            
            # Update strategy statistics
            strategy = self.strategies.get(order.symbol)
            if strategy and order.signal_id.startswith(f"{self.strategy_key}-"):
                won = profit > 0
                strategy.record_outcome(order.grid_level, won)
            
            await db.commit()
            
            logger.info(
                f"Contract settled: {contract_id} → {status}, "
                f"profit={order.profit:.2f}"
            )
            return True
    
    async def _on_balance_update(self, balance_data: Dict):
        """Handle balance updates."""
        new_balance = balance_data.get("balance")
        if new_balance is not None:
            async with self.db_factory() as db:
                daily_state = await self.risk_engine._get_daily_state(db)
                if daily_state:
                    daily_state.current_balance = new_balance
                    await db.commit()
    
    # ── Reconciliation ───────────────────────────────────────────────────
    
    async def reconcile_after_reconnect(self):
        """
        Correction #6: Full reconciliation after reconnection.
        - Check for UNKNOWN orders
        - Match open contracts with our records
        - Rebuild risk state
        """
        if not self.broker:
            return
        
        logger.info("Starting post-reconnect reconciliation...")
        
        # Rebuild recent closed bars after reconnect, then resume only the fixed
        # BOOM1000 tick subscription. Reconciliation below gates new entries.
        self._forming_bars.clear()
        now = time.time()
        for timeframe, granularity in TIMEFRAME_SECONDS.items():
            history = await self.broker.get_candles(BOOM_SYMBOL, granularity=granularity, count=1000)
            self.strategy.seed_bars(
                timeframe,
                self._closed_candles(history, granularity, now),
            )
        first_tick = await self.broker.subscribe_ticks(BOOM_SYMBOL, self._on_tick)
        if first_tick:
            await self._on_tick(first_tick)
        await self.broker.subscribe_balance(self._on_balance_update)
        recon_result = await self.broker.reconcile()
        await self._reconcile_database(recon_result)
        for contract in recon_result.get("open_contracts", []):
            contract_id = contract.get("contract_id")
            if contract_id:
                await self.broker.subscribe_contract(int(contract_id), self._on_contract_update)
        await self._recover_missing_contracts(recon_result.get("open_contracts", []))

        async with self.db_factory() as db:
            # 2. Check for UNKNOWN orders
            result = await db.execute(
                select(Order).where(
                    Order.account_id == self.account_id,
                    Order.status == OrderStatus.UNKNOWN
                )
            )
            unknown_orders = result.scalars().all()
            
            broker_contracts = {c["contract_id"] for c in recon_result.get("open_contracts", [])}
            
            unresolved = False
            for order in unknown_orders:
                if order.deriv_contract_id and order.deriv_contract_id in broker_contracts:
                    # Found the contract - it exists on broker
                    order.status = OrderStatus.CONFIRMED
                    logger.info(f"UNKNOWN order resolved: {order.correlation_id} → confirmed")
                else:
                    # Absence from the open portfolio does not prove the buy failed;
                    # it may already have settled while the connection was down.
                    unresolved = True
                    logger.error("Order %s remains UNKNOWN after reconciliation", order.correlation_id)
            
            # 3. Update balance
            if recon_result.get("balance"):
                daily_state = await self.risk_engine._get_daily_state(db)
                if daily_state:
                    daily_state.current_balance = recon_result["balance"]
            
            await db.commit()
            if unresolved:
                self.broker.is_reconciled = False
        
        logger.info("Reconciliation complete")
    
    # ── Helpers ──────────────────────────────────────────────────────────
    
    async def _get_account(self, db: AsyncSession) -> Optional[BrokerAccount]:
        result = await db.execute(
            select(BrokerAccount).where(BrokerAccount.id == self.account_id)
        )
        return result.scalar_one_or_none()

    async def _ensure_local_account(
        self, db: AsyncSession, api_token: str, deriv_account_id: str
    ) -> BrokerAccount:
        """Persist the demo account and encrypted token used for audit and recovery."""
        account = await db.scalar(
            select(BrokerAccount).where(BrokerAccount.account_id == deriv_account_id)
        )
        if account and account.account_mode != AccountMode.DEMO:
            raise RuntimeError("Only Deriv demo accounts are allowed")
        if not account:
            user = await db.scalar(select(User).where(User.email == "local-operator@localhost.invalid"))
            if not user:
                user = User(
                    email="local-operator@localhost.invalid",
                    hashed_password=hashlib.sha256(secrets.token_bytes(32)).hexdigest(),
                    is_active=True,
                )
                db.add(user)
                await db.flush()
            account = BrokerAccount(
                user_id=user.id,
                account_id=deriv_account_id,
                account_mode=AccountMode.DEMO,
                currency=self.broker.currency or "USD",
                is_active=True,
            )
            db.add(account)
        account.api_token_encrypted = Fernet(settings.FERNET_KEY.encode()).encrypt(
            api_token.encode()
        ).decode()
        account.is_active = True
        # Persist the operator's explicit Start action, even if recovery blocks entries.
        account.is_trading_enabled = True
        await db.commit()
        await db.refresh(account)
        return account

    async def _reconcile_database(self, recon: Dict):
        """Persist broker positions and tie recovered positions to known orders."""
        contracts = recon.get("open_contracts", [])
        open_ids = {int(item["contract_id"]) for item in contracts if item.get("contract_id")}
        async with self.db_factory() as db:
            for item in contracts:
                contract_id = int(item["contract_id"])
                order = await db.scalar(
                    select(Order).where(
                        Order.account_id == self.account_id,
                        Order.deriv_contract_id == contract_id,
                    )
                )
                contract = await db.scalar(
                    select(Contract).where(Contract.deriv_contract_id == contract_id)
                )
                if not contract:
                    contract = Contract(
                        account_id=self.account_id,
                        order_id=order.id if order else None,
                        deriv_contract_id=contract_id,
                        symbol=item.get("underlying") or item.get("underlying_symbol") or BOOM_SYMBOL,
                        contract_type=item.get("contract_type", ""),
                        stake=float(item.get("buy_price") or 0),
                        buy_price=float(item.get("buy_price") or 0),
                        is_open=True,
                        status="open",
                    )
                    db.add(contract)
                else:
                    contract.is_open = True
                    contract.status = "open"
                if order and order.status == OrderStatus.UNKNOWN:
                    order.status = OrderStatus.CONFIRMED
                    order.confirmed_at = datetime.now(timezone.utc)
            if recon.get("balance") is not None:
                state = await self.risk_engine._get_daily_state(db)
                if state:
                    state.current_balance = recon["balance"]
            unresolved = await db.scalar(
                select(func.count(Order.id)).where(
                    Order.account_id == self.account_id,
                    Order.status.in_([OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.UNKNOWN]),
                    Order.deriv_contract_id.is_(None),
                )
            ) or 0
            await db.commit()
        if unresolved:
            self.broker.is_reconciled = False

    async def _recover_missing_contracts(self, broker_positions: list):
        """Query locally tracked contracts absent from the current open portfolio."""
        open_ids = {int(item["contract_id"]) for item in broker_positions if item.get("contract_id")}
        async with self.db_factory() as db:
            result = await db.execute(
                select(Contract).where(
                    Contract.account_id == self.account_id,
                    Contract.is_open.is_(True),
                )
            )
            local_positions = result.scalars().all()
        for position in local_positions:
            if position.deriv_contract_id in open_ids:
                continue
            try:
                details = await self.broker.subscribe_contract(
                    int(position.deriv_contract_id), self._on_contract_update
                )
                if details.get("status") in {"won", "lost", "sold", "expired"}:
                    await self._on_contract_update(details)
            except Exception:
                logger.exception("Could not recover contract %s", position.deriv_contract_id)
    
    async def _load_grid_configs(self, db: AsyncSession) -> List[GridConfiguration]:
        result = await db.execute(
            select(GridConfiguration)
            .where(GridConfiguration.account_id == self.account_id)
            .order_by(GridConfiguration.id)
        )
        return list(result.scalars().all())
    
    async def _create_default_grid_config(self, db: AsyncSession) -> GridConfiguration:
        config = GridConfiguration(
            account_id=self.account_id,
            symbol=BOOM_SYMBOL,
            is_active=False,
            levels_per_side=0,
            spacing_pips=0,
            contract_duration=0,
            stake_per_contract=settings.BOOM_DEFAULT_STAKE,
            strategy_key=BOOM_STRATEGY_KEY,
            trade_above=True,
            trade_below=True
        )
        db.add(config)
        await db.commit()
        await db.refresh(config)
        return config
    
    def _get_current_price_estimate(self) -> float:
        """Return the latest known BOOM1000 quote."""
        if self.broker:
            return self.broker.last_quotes.get(BOOM_SYMBOL, 0.0)
        return 0.0
    
    async def _log_audit(self, db: AsyncSession, action: AuditAction, description: str):
        log = AuditLog(
            account_id=self.account_id,
            action=action,
            description=description
        )
        db.add(log)
        await db.commit()
    
    def get_engine_status(self) -> Dict:
        """Get engine status for dashboard."""
        primary = self.strategy
        strategy_status = primary.get_status() if primary else None
        return {
            "status": "running" if self.is_running else "stopped",
            "is_running": self.is_running,
            "is_trading_active": bool(
                self.is_trading_active and self.broker
                and self.broker.is_connected and self.broker.is_reconciled
            ),
            "is_connected": self.broker.is_connected if self.broker else False,
            "is_authenticated": self.broker.is_authenticated if self.broker else False,
            "is_reconciled": self.broker.is_reconciled if self.broker else False,
            "symbol": BOOM_SYMBOL if primary else None,
            "symbols": [BOOM_SYMBOL] if primary else [],
            "strategy_key": BOOM_STRATEGY_KEY,
            "strategy_name": get_strategy_name(BOOM_STRATEGY_KEY),
            "current_price": self.broker.last_quotes.get(BOOM_SYMBOL) if self.broker else None,
            "tick_count": self._tick_count,
            "bar_counts": strategy_status.get("bars_seen", {}) if strategy_status else {},
            "account_id": self.broker.account_id if self.broker else None,
            "balance": self.broker.balance if self.broker else None,
            "currency": self.broker.currency if self.broker else None,
            "strategy_status": strategy_status,
        }
