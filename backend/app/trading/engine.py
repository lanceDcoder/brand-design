"""
Trading Engine - Orchestrates strategy signals, risk checks, and execution.

Correction #7: Separated from FastAPI server processes.
Trading workers run independently with durable state and single execution owner.
"""
import asyncio
import logging
import uuid
from typing import Optional, Dict, Callable
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.models.models import (
    Order, OrderStatus, Contract, BrokerAccount, GridConfiguration,
    AuditLog, AuditAction, DailyTradingState
)
from app.trading.broker import DerivClient
from app.trading.strategy import GridStrategy
from app.trading.risk import RiskEngine

logger = logging.getLogger(__name__)


class TradingEngine:
    """
    Core trading engine that coordinates all components.
    
    Flow:
    1. Tick received → Strategy.on_tick()
    2. Signal generated → RiskEngine.pre_order_check()
    3. Risk approved → ExecutionEngine.buy_contract()
    4. Contract tracked → Order + Contract records
    5. Settlement received → RiskEngine.record_settlement()
    """
    
    def __init__(self, account_id: int, db_session_factory: async_sessionmaker):
        self.account_id = account_id
        self.db_factory = db_session_factory
        
        # Components (initialized in start())
        self.broker: Optional[DerivClient] = None
        self.strategy: Optional[GridStrategy] = None
        self.risk_engine: Optional[RiskEngine] = None
        
        # State
        self.is_running = False
        self.is_trading_active = False  # Controlled by user via dashboard
        self._pending_orders: Dict[str, Order] = {}  # correlation_id → Order
        
        # Tick tracking
        self._tick_count = 0
        self._last_tick_epoch = 0
    
    async def start(self, api_token: str):
        """
        Start the trading engine.
        
        Correction #6: Must complete reconciliation before enabling trading.
        """
        logger.info(f"Starting trading engine for account {self.account_id}")
        
        # 1. Connect to Deriv
        self.broker = DerivClient()
        connected = await self.broker.connect()
        if not connected:
            raise RuntimeError("Failed to connect to Deriv API")
        
        # 2. Authenticate
        authenticated = await self.broker.authenticate(api_token)
        if not authenticated:
            raise RuntimeError("Failed to authenticate with Deriv API")
        
        # 3. Initialize risk engine
        self.risk_engine = RiskEngine(self.account_id)
        
        async with self.db_factory() as db:
            # 4. Initialize daily state
            await self.risk_engine.initialize_daily_state(
                db, self.broker.balance or 0
            )
            
            # 5. Load grid configuration
            grid_config = await self._load_grid_config(db)
            if not grid_config:
                logger.warning("No grid configuration found - creating default")
                grid_config = await self._create_default_grid_config(db)
            
            # 6. Initialize strategy
            anchor = grid_config.anchor_price or self._get_current_price_estimate()
            self.strategy = GridStrategy(
                symbol=grid_config.symbol,
                anchor_price=anchor,
                levels_per_side=grid_config.levels_per_side,
                spacing_pips=grid_config.spacing_pips,
                stake=grid_config.stake_per_contract,
                duration_ticks=grid_config.contract_duration
            )
        
        # 7. Subscribe to market data
        await self.broker.subscribe_ticks(self.strategy.symbol, self._on_tick)
        await self.broker.subscribe_balance(self._on_balance_update)
        await self.broker.subscribe_open_contracts(self._on_contract_update)
        
        # 8. Reconcile (correction #6: must complete before trading)
        await self.broker.reconcile()
        
        self.is_running = True
        
        # Log audit event
        async with self.db_factory() as db:
            await self._log_audit(db, AuditAction.BOT_STARTED, 
                                 f"Trading engine started for {self.strategy.symbol}")
        
        logger.info(f"Trading engine running: {self.strategy.symbol}, "
                   f"anchor={self.strategy.anchor_price}")
    
    async def stop(self):
        """Graceful shutdown."""
        self.is_running = False
        self.is_trading_active = False
        
        if self.broker:
            await self.broker.disconnect()
        
        async with self.db_factory() as db:
            await self._log_audit(db, AuditAction.BOT_STOPPED, "Trading engine stopped")
        
        logger.info("Trading engine stopped")
    
    async def enable_trading(self, enabled: bool = True):
        """Enable or disable trading (separate from engine running state)."""
        if not self.broker or not self.broker.is_reconciled:
            logger.error("Cannot enable trading: not reconciled")
            return False
        
        self.is_trading_active = enabled
        
        async with self.db_factory() as db:
            account = await self._get_account(db)
            if account:
                account.is_trading_enabled = enabled
                await db.commit()
            
            action = AuditAction.BOT_RESUMED if enabled else AuditAction.BOT_PAUSED
            await self._log_audit(db, action, f"Trading {'enabled' if enabled else 'disabled'}")
        
        logger.info(f"Trading {'enabled' if enabled else 'disabled'}")
        return True
    
    # ── Tick Processing ──────────────────────────────────────────────────
    
    async def _on_tick(self, tick: Dict):
        """
        Process incoming tick through strategy.
        This runs in the broker's listener loop.
        """
        if not self.is_running or not self.is_trading_active:
            return
        
        if not self.strategy:
            return
        
        self._tick_count += 1
        self._last_tick_epoch = tick.get("epoch", 0)
        
        # Check if data is fresh (correction #6)
        if not self.broker.is_data_fresh(self.strategy.symbol):
            logger.warning("Stale data detected - blocking new entries")
            return
        
        # Process through strategy
        signal = self.strategy.on_tick(tick)
        
        if signal:
            # Execute signal (with risk checks)
            asyncio.create_task(self._execute_signal(signal))
    
    async def _execute_signal(self, signal: Dict):
        """
        Execute a strategy signal through the full pipeline:
        Risk check → Order creation → Broker submission → Tracking
        """
        correlation_id = f"order-{uuid.uuid4().hex[:12]}"
        
        async with self.db_factory() as db:
            # 1. Risk check (correction #4: hard limits)
            check_result = await self.risk_engine.pre_order_check(
                db, signal["stake"], signal["symbol"]
            )
            
            if not check_result.approved:
                logger.warning(f"Signal rejected by risk engine: {check_result.reason}")
                return
            
            # 2. Create order record (correction #3: persistent state)
            order = Order(
                account_id=self.account_id,
                correlation_id=correlation_id,
                signal_id=signal["signal_id"],
                symbol=signal["symbol"],
                contract_type=signal["contract_type"],
                stake=signal["stake"],
                duration=signal["duration"],
                grid_level=signal.get("grid_level"),
                grid_direction="BELOW" if signal["contract_type"] == "CALL" else "ABOVE",
                status=OrderStatus.PENDING,
                submission_attempts=0
            )
            db.add(order)
            await db.commit()
            await db.refresh(order)
            
            self._pending_orders[correlation_id] = order
        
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
                    duration=order.duration,
                    correlation_id=correlation_id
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
        
        is_sold = contract_data.get("is_sold", False)
        is_expired = contract_data.get("is_expired", False)
        
        if is_sold or is_expired:
            # Contract has settled
            await self._handle_settlement(contract_data)
    
    async def _handle_settlement(self, contract_data: Dict):
        """Process contract settlement and update all records."""
        contract_id = contract_data.get("contract_id")
        status = contract_data.get("status")  # "won", "lost", "expired"
        payout = contract_data.get("payout", 0)
        
        async with self.db_factory() as db:
            # Find the order
            result = await db.execute(
                select(Order).where(Order.deriv_contract_id == contract_id)
            )
            order = result.scalar_one_or_none()
            
            if not order:
                logger.warning(f"Settlement for unknown contract: {contract_id}")
                return
            
            # Update order
            order.status = OrderStatus.WON if status == "won" else OrderStatus.LOST
            order.settled_at = datetime.now(timezone.utc)
            order.payout = payout
            order.profit = (payout - order.stake) if payout else -order.stake
            order.buy_price = contract_data.get("buy_price", order.buy_price)
            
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
            
            # Update strategy statistics
            if self.strategy:
                won = status == "won"
                self.strategy.record_outcome(order.grid_level, won)
            
            await db.commit()
            
            logger.info(
                f"Contract settled: {contract_id} → {status}, "
                f"profit={order.profit:.2f}"
            )
    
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
        
        # 1. Broker-level reconciliation
        recon_result = await self.broker.reconcile()
        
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
            
            for order in unknown_orders:
                if order.deriv_contract_id and order.deriv_contract_id in broker_contracts:
                    # Found the contract - it exists on broker
                    order.status = OrderStatus.CONFIRMED
                    logger.info(f"UNKNOWN order resolved: {order.correlation_id} → confirmed")
                else:
                    # Contract not found on broker - likely failed
                    order.status = OrderStatus.FAILED
                    order.error_message = "Not found during reconciliation"
                    await self.risk_engine.release_reservation(order.stake)
                    logger.info(f"UNKNOWN order resolved: {order.correlation_id} → failed")
            
            # 3. Update balance
            if recon_result.get("balance"):
                daily_state = await self.risk_engine._get_daily_state(db)
                if daily_state:
                    daily_state.current_balance = recon_result["balance"]
            
            await db.commit()
        
        logger.info("Reconciliation complete")
    
    # ── Helpers ──────────────────────────────────────────────────────────
    
    async def _get_account(self, db: AsyncSession) -> Optional[BrokerAccount]:
        result = await db.execute(
            select(BrokerAccount).where(BrokerAccount.id == self.account_id)
        )
        return result.scalar_one_or_none()
    
    async def _load_grid_config(self, db: AsyncSession) -> Optional[GridConfiguration]:
        result = await db.execute(
            select(GridConfiguration).where(
                GridConfiguration.account_id == self.account_id
            )
        )
        return result.scalar_one_or_none()
    
    async def _create_default_grid_config(self, db: AsyncSession) -> GridConfiguration:
        config = GridConfiguration(
            account_id=self.account_id,
            symbol=settings.GRID_SYMBOL,
            is_active=False,
            levels_per_side=settings.GRID_LEVELS_PER_SIDE,
            spacing_pips=settings.GRID_SPACING_PIPS,
            contract_duration=settings.GRID_CONTRACT_DURATION,
            stake_per_contract=settings.GRID_DEFAULT_STAKE,
            trade_above=True,
            trade_below=True
        )
        db.add(config)
        await db.commit()
        await db.refresh(config)
        return config
    
    def _get_current_price_estimate(self) -> float:
        """Get current price for grid anchor initialization."""
        return self._last_tick_epoch  # Fallback
    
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
        return {
            "is_running": self.is_running,
            "is_trading_active": self.is_trading_active,
            "is_connected": self.broker.is_connected if self.broker else False,
            "is_authenticated": self.broker.is_authenticated if self.broker else False,
            "is_reconciled": self.broker.is_reconciled if self.broker else False,
            "symbol": self.strategy.symbol if self.strategy else None,
            "anchor_price": self.strategy.anchor_price if self.strategy else None,
            "current_price": self.strategy._current_price if self.strategy else None,
            "tick_count": self._tick_count,
            "account_id": self.broker.account_id if self.broker else None,
            "balance": self.broker.balance if self.broker else None,
            "currency": self.broker.currency if self.broker else None,
            "grid_status": self.strategy.get_status() if self.strategy else None
        }
