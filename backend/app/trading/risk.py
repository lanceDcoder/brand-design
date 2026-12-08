"""
Risk Engine - Hard limits, exposure reservations, and circuit breaker.

Correction #4: Risk limits must be truly hard.
- Drawdown includes realized + unrealized + committed exposure
- Exposure reserved atomically before order submission
- Circuit breaker is persistent (survives restarts)
- Dashboard override cannot silently bypass safety limits
"""
import logging
import math
from typing import Optional, Tuple, Dict
from datetime import datetime, timezone, timedelta
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import (
    Order, OrderStatus, DailyTradingState, RiskEvent, RiskEventType, BrokerAccount
)

logger = logging.getLogger(__name__)


class RiskCheckResult:
    """Result of a risk check with clear rejection reasons."""
    
    def __init__(self, approved: bool, reason: str = "", reserved_exposure: float = 0.0):
        self.approved = approved
        self.reason = reason
        self.reserved_exposure = reserved_exposure
    
    @classmethod
    def approved_result(cls, exposure: float = 0.0):
        return cls(approved=True, reserved_exposure=exposure)
    
    @classmethod
    def rejected_result(cls, reason: str):
        return cls(approved=False, reason=reason)


class RiskEngine:
    """
    Enforces risk limits with persistent state.
    
    All checks are atomic: exposure is reserved before order submission
    and released on failure/settlement.
    """
    
    def __init__(self, account_id: int):
        self.account_id = account_id
        self._reserved_exposure: float = 0.0  # In-memory reservation for pending orders
    
    async def pre_order_check(
        self,
        db: AsyncSession,
        stake: float,
        symbol: str,
        max_open_contracts: Optional[int] = None,
    ) -> RiskCheckResult:
        """
        Check all risk limits before submitting an order.
        Returns approved/rejected with specific reason.
        """
        if not isinstance(stake, (int, float)) or not math.isfinite(stake) or stake <= 0:
            return RiskCheckResult.rejected_result("Stake must be a positive amount")

        # 1. Circuit breaker check
        breaker_check = await self._check_circuit_breaker(db)
        if not breaker_check.approved:
            return breaker_check
        
        # 2. Trading enabled check
        account = await self._get_account(db)
        if not account or not account.is_trading_enabled:
            return RiskCheckResult.rejected_result("Trading is disabled for this account")
        
        if account.circuit_breaker_tripped:
            return RiskCheckResult.rejected_result("Circuit breaker is tripped")
        
        # 3. Daily loss limit check
        daily_state = await self._get_daily_state(db)
        if not daily_state:
            return RiskCheckResult.rejected_result("Daily trading state not initialized")
        
        if daily_state.is_breaker_tripped:
            return RiskCheckResult.rejected_result(
                f"Daily circuit breaker tripped: {daily_state.breaker_reason}"
            )

        # Worst-case option loss is the sum of realized losses, open stakes,
        # pending reservations, and this proposed stake.
        current_loss = abs(min(0, daily_state.realized_pnl + daily_state.unrealized_pnl))
        max_loss = settings.MAX_DAILY_LOSS_USD
        total_exposure = await self._calculate_total_exposure(db)
        projected_loss = current_loss + total_exposure + self._reserved_exposure + stake
        if projected_loss > max_loss:
            await self._log_risk_event(
                db, RiskEventType.DAILY_LOSS_LIMIT_APPROACHING, "WARNING",
                f"Order would exceed daily loss limit: {projected_loss:.2f} > {max_loss:.2f}",
                {"stake": stake, "current_loss": current_loss, "max_loss": max_loss}
            )
            return RiskCheckResult.rejected_result(
                f"Would exceed daily loss limit: ${projected_loss:.2f} > ${max_loss:.2f}"
            )
        
        # 4. Max open contracts check. A strategy may impose a tighter cap
        # than the configured account-wide ceiling; it can never raise it.
        effective_open_cap = settings.MAX_OPEN_CONTRACTS
        if max_open_contracts is not None:
            if not isinstance(max_open_contracts, int) or max_open_contracts <= 0:
                return RiskCheckResult.rejected_result("Open contract cap must be positive")
            effective_open_cap = min(effective_open_cap, max_open_contracts)
        open_count = await self._count_open_contracts(db)
        if open_count >= effective_open_cap:
            await self._log_risk_event(
                db, RiskEventType.MAX_POSITIONS_REACHED, "WARNING",
                f"Max open contracts reached: {open_count}/{effective_open_cap}",
                {"open_count": open_count}
            )
            return RiskCheckResult.rejected_result(
                f"Max open contracts reached: {open_count}/{effective_open_cap}"
            )
        
        # 5. Stake limit check
        if stake > settings.MAX_STAKE_PER_CONTRACT:
            return RiskCheckResult.rejected_result(
                f"Stake ${stake:.2f} exceeds max ${settings.MAX_STAKE_PER_CONTRACT:.2f}"
            )
        
        # 6. Total exposure check (including reservation)
        projected_exposure = total_exposure + self._reserved_exposure + stake
        if projected_exposure > settings.MAX_TOTAL_EXPOSURE_USD:
            await self._log_risk_event(
                db, RiskEventType.EXPOSURE_LIMIT_HIT, "WARNING",
                f"Total exposure would exceed limit: {projected_exposure:.2f} > {settings.MAX_TOTAL_EXPOSURE_USD:.2f}",
                {"total_exposure": total_exposure, "reserved": self._reserved_exposure, "stake": stake}
            )
            return RiskCheckResult.rejected_result(
                f"Total exposure would exceed limit: ${projected_exposure:.2f} > ${settings.MAX_TOTAL_EXPOSURE_USD:.2f}"
            )
        
        # All checks passed - reserve exposure atomically
        self._reserved_exposure += stake
        
        return RiskCheckResult.approved_result(stake)
    
    async def release_reservation(self, stake: float):
        """Release reserved exposure after order failure or settlement."""
        self._reserved_exposure = max(0, self._reserved_exposure - stake)
    
    async def record_settlement(self, db: AsyncSession, profit: float, stake: float):
        """Update daily state after contract settlement."""
        daily_state = await self._get_daily_state(db)
        if not daily_state:
            return
        
        daily_state.realized_pnl += profit
        daily_state.total_pnl = daily_state.realized_pnl + daily_state.unrealized_pnl
        daily_state.total_trades += 1
        
        if profit > 0:
            daily_state.winning_trades += 1
        else:
            daily_state.losing_trades += 1
        
        # Check if circuit breaker should trip
        if daily_state.realized_pnl < -settings.MAX_DAILY_LOSS_USD:
            daily_state.is_breaker_tripped = True
            daily_state.breaker_tripped_at = datetime.now(timezone.utc)
            daily_state.breaker_reason = (
                f"Daily loss ${abs(daily_state.realized_pnl):.2f} "
                f"exceeded limit ${settings.MAX_DAILY_LOSS_USD:.2f}"
            )
            
            # Also trip account-level breaker
            account = await self._get_account(db)
            if account:
                account.circuit_breaker_tripped = True
                account.is_trading_enabled = False
            
            await self._log_risk_event(
                db, RiskEventType.CIRCUIT_BREAKER_TRIPPED, "CRITICAL",
                daily_state.breaker_reason,
                {"realized_pnl": daily_state.realized_pnl, "limit": settings.MAX_DAILY_LOSS_USD}
            )
            
            logger.critical(f"CIRCUIT BREAKER TRIPPED: {daily_state.breaker_reason}")
        
        await db.commit()
    
    async def initialize_daily_state(self, db: AsyncSession, current_balance: float):
        """Initialize or reset daily trading state."""
        today = datetime.now(timezone.utc).date()
        
        result = await db.execute(
            select(DailyTradingState).where(
                DailyTradingState.account_id == self.account_id
            )
        )
        state = result.scalar_one_or_none()

        # Durable unresolved orders are counted by _calculate_total_exposure;
        # rebuilding them here would count the same stake twice after restart.
        self._reserved_exposure = 0.0
        
        if state and state.trading_date.date() == today:
            # Already initialized today
            return state
        
        if state:
            # New day - reset
            state.trading_date = datetime.now(timezone.utc)
            state.start_of_day_balance = current_balance
            state.current_balance = current_balance
            state.realized_pnl = 0.0
            state.unrealized_pnl = 0.0
            state.total_pnl = 0.0
            state.total_trades = 0
            state.winning_trades = 0
            state.losing_trades = 0
            state.is_breaker_tripped = False
            state.breaker_tripped_at = None
            state.breaker_reason = None
        else:
            # First time
            state = DailyTradingState(
                account_id=self.account_id,
                trading_date=datetime.now(timezone.utc),
                start_of_day_balance=current_balance,
                current_balance=current_balance,
                realized_pnl=0.0,
                unrealized_pnl=0.0,
                total_pnl=0.0,
                total_trades=0,
                winning_trades=0,
                losing_trades=0,
                is_breaker_tripped=False
            )
            db.add(state)
        
        await db.commit()
        logger.info(f"Daily state initialized: start_balance={current_balance}")
        return state
    
    async def reset_circuit_breaker(self, db: AsyncSession, user_id: int, 
                                     reason: str = "Manual reset") -> bool:
        """
        Reset circuit breaker - requires explicit action.
        This is an audited operation.
        """
        daily_state = await self._get_daily_state(db)
        if not daily_state:
            return False
        
        account = await self._get_account(db)
        if not account:
            return False
        
        was_tripped = daily_state.is_breaker_tripped
        
        daily_state.is_breaker_tripped = False
        daily_state.breaker_tripped_at = None
        daily_state.breaker_reason = None
        account.circuit_breaker_tripped = False
        
        await self._log_risk_event(
            db, RiskEventType.CIRCUIT_BREAKER_RESET, "INFO",
            f"Circuit breaker reset: {reason}",
            {"was_tripped": was_tripped}
        )
        
        await db.commit()
        logger.info(f"Circuit breaker reset by user {user_id}: {reason}")
        return True
    
    async def get_risk_summary(self, db: AsyncSession) -> Dict:
        """Get current risk state for dashboard display."""
        daily_state = await self._get_daily_state(db)
        open_count = await self._count_open_contracts(db)
        total_exposure = await self._calculate_total_exposure(db)
        if not daily_state:
            return {"error": "Daily state not initialized"}
        
        return {
            "start_of_day_balance": daily_state.start_of_day_balance,
            "current_balance": daily_state.current_balance,
            "realized_pnl": daily_state.realized_pnl,
            "unrealized_pnl": daily_state.unrealized_pnl,
            "total_pnl": daily_state.total_pnl,
            "total_trades": daily_state.total_trades,
            "winning_trades": daily_state.winning_trades,
            "losing_trades": daily_state.losing_trades,
            "win_rate": (
                daily_state.winning_trades / daily_state.total_trades * 100
                if daily_state.total_trades > 0 else 0
            ),
            "open_contracts": open_count,
            "max_open_contracts": settings.MAX_OPEN_CONTRACTS,
            "total_exposure": total_exposure + self._reserved_exposure,
            "reserved_exposure": self._reserved_exposure,
            "max_total_exposure": settings.MAX_TOTAL_EXPOSURE_USD,
            "daily_loss_limit": settings.MAX_DAILY_LOSS_USD,
            "is_breaker_tripped": daily_state.is_breaker_tripped,
            "breaker_reason": daily_state.breaker_reason,
            "trading_enabled": await self._is_trading_enabled(db)
        }
    
    # ── Private Helpers ──────────────────────────────────────────────────
    
    async def _check_circuit_breaker(self, db: AsyncSession) -> RiskCheckResult:
        """Check if circuit breaker is tripped."""
        daily_state = await self._get_daily_state(db)
        if daily_state and daily_state.is_breaker_tripped:
            # Check if cooldown has passed
            if daily_state.breaker_tripped_at:
                cooldown = timedelta(minutes=settings.CIRCUIT_BREAKER_COOLDOWN_MINUTES)
                if datetime.now(timezone.utc) - daily_state.breaker_tripped_at < cooldown:
                    return RiskCheckResult.rejected_result(
                        f"Circuit breaker tripped. Cooldown active until "
                        f"{(daily_state.breaker_tripped_at + cooldown).isoformat()}"
                    )
        return RiskCheckResult.approved_result()
    
    async def _get_account(self, db: AsyncSession) -> Optional[BrokerAccount]:
        result = await db.execute(
            select(BrokerAccount).where(BrokerAccount.id == self.account_id)
        )
        return result.scalar_one_or_none()
    
    async def _get_daily_state(self, db: AsyncSession) -> Optional[DailyTradingState]:
        result = await db.execute(
            select(DailyTradingState).where(
                DailyTradingState.account_id == self.account_id
            )
        )
        return result.scalar_one_or_none()
    
    async def _count_open_contracts(self, db: AsyncSession) -> int:
        from app.models.models import Contract
        broker_open = await db.scalar(
            select(func.count(Contract.id)).where(
                Contract.account_id == self.account_id, Contract.is_open.is_(True)
            )
        ) or 0
        unresolved = await db.scalar(
            select(func.count(Order.id)).where(
                Order.account_id == self.account_id,
                Order.status.in_([OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.UNKNOWN]),
                Order.deriv_contract_id.is_(None),
            )
        ) or 0
        return int(broker_open + unresolved)

    async def _calculate_total_exposure(self, db: AsyncSession) -> float:
        """Sum of stakes for all open/unsettled contracts."""
        from app.models.models import Contract
        broker_exposure = await db.scalar(
            select(func.coalesce(func.sum(Contract.stake), 0)).where(
                Contract.account_id == self.account_id, Contract.is_open.is_(True)
            )
        ) or 0.0
        unresolved_exposure = await db.scalar(
            select(func.coalesce(func.sum(Order.stake), 0)).where(
                Order.account_id == self.account_id,
                Order.status.in_([OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.UNKNOWN]),
                Order.deriv_contract_id.is_(None),
            )
        ) or 0.0
        return float(broker_exposure + unresolved_exposure)
    
    async def _is_trading_enabled(self, db: AsyncSession) -> bool:
        account = await self._get_account(db)
        return account.is_trading_enabled if account else False
    
    async def _log_risk_event(self, db: AsyncSession, event_type: RiskEventType,
                              severity: str, message: str, details: Dict = None):
        """Persist risk event for audit trail."""
        daily_state = await self._get_daily_state(db)
        
        event = RiskEvent(
            account_id=self.account_id,
            event_type=event_type,
            severity=severity,
            current_balance=daily_state.current_balance if daily_state else None,
            daily_pnl=daily_state.realized_pnl if daily_state else None,
            open_contracts_count=await self._count_open_contracts(db),
            total_exposure=await self._calculate_total_exposure(db),
            message=message,
            details=details or {}
        )
        db.add(event)
        await db.commit()
