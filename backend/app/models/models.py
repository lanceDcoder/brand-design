"""Database models for persistent execution state, risk tracking, and audit trail."""
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Enum, Text,
    ForeignKey, BigInteger, Index, JSON, MetaData
)
from sqlalchemy.orm import relationship, declarative_base
from sqlalchemy.sql import func
import enum

# Keep this bot's tables separate from other applications sharing the same
# Supabase/PostgreSQL project (for example, a public.orders table with a
# different schema).
Base = declarative_base(metadata=MetaData(schema="deriv_grid_bot"))


# ── Enums ────────────────────────────────────────────────────────────────────

class AccountMode(str, enum.Enum):
    DEMO = "demo"
    REAL = "real"


class OrderStatus(str, enum.Enum):
    """Correction #3: explicit 'unknown' state for uncertain submissions."""
    PENDING = "pending"              # Signal generated, not yet submitted
    SUBMITTED = "submitted"          # Sent to broker, awaiting confirmation
    CONFIRMED = "confirmed"          # Broker confirmed contract ID
    UNKNOWN = "unknown"              # Submission outcome unknown (network issue)
    FILLED = "filled"                # Contract opened
    EXPIRED = "expired"              # Contract expired
    WON = "won"                      # Contract settled profitably
    LOST = "lost"                    # Contract settled at loss
    SOLD = "sold"                    # Sold early (if applicable)
    CANCELLED = "cancelled"          # Cancelled before fill
    REJECTED = "rejected"            # Broker rejected
    FAILED = "failed"                # Submission failed


class RiskEventType(str, enum.Enum):
    CIRCUIT_BREAKER_TRIPPED = "circuit_breaker_tripped"
    CIRCUIT_BREAKER_RESET = "circuit_breaker_reset"
    DAILY_LOSS_LIMIT_APPROACHING = "daily_loss_limit_approaching"
    MAX_POSITIONS_REACHED = "max_positions_reached"
    STALE_DATA_DETECTED = "stale_data_detected"
    RECONCILIATION_FAILED = "reconciliation_failed"
    EXPOSURE_LIMIT_HIT = "exposure_limit_hit"


class AuditAction(str, enum.Enum):
    BOT_STARTED = "bot_started"
    BOT_STOPPED = "bot_stopped"
    BOT_PAUSED = "bot_paused"
    BOT_RESUMED = "bot_resumed"
    EMERGENCY_STOP = "emergency_stop"
    STRATEGY_CONFIG_CHANGED = "strategy_config_changed"
    RISK_LIMIT_CHANGED = "risk_limit_changed"
    ACCOUNT_SWITCHED = "account_switched"
    LIVE_MODE_ENABLED = "live_mode_enabled"
    MANUAL_TRADE = "manual_trade"


# ── Models ───────────────────────────────────────────────────────────────────

class User(Base):
    """Application user with authentication."""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    accounts = relationship("BrokerAccount", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")


class BrokerAccount(Base):
    """Deriv broker account with encrypted API token."""
    __tablename__ = "broker_accounts"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Encrypted at rest using Fernet
    api_token_encrypted = Column(Text, nullable=False)
    
    account_id = Column(String(64), nullable=False, index=True)  # Deriv account ID (e.g., CR12345)
    account_mode = Column(Enum(AccountMode), nullable=False, default=AccountMode.DEMO)
    currency = Column(String(8), nullable=False, default="USD")
    is_active = Column(Boolean, default=True)
    
    # Risk state
    is_trading_enabled = Column(Boolean, default=False)  # Must be explicitly enabled
    circuit_breaker_tripped = Column(Boolean, default=False)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    user = relationship("User", back_populates="accounts")
    orders = relationship("Order", back_populates="account")
    contracts = relationship("Contract", back_populates="account")
    
    __table_args__ = (
        Index("idx_account_user_active", "user_id", "is_active"),
    )


class Order(Base):
    """
    Correction #3: Persistent order state with deduplication.
    Every signal → order gets a unique correlation_id.
    Orders in UNKNOWN state must be reconciled before retry.
    """
    __tablename__ = "orders"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Account link
    account_id = Column(Integer, ForeignKey("broker_accounts.id"), nullable=False)
    
    # Deduplication
    correlation_id = Column(String(64), unique=True, nullable=False, index=True)
    signal_id = Column(String(64), nullable=False, index=True)  # Strategy signal that triggered this
    
    # Order details
    symbol = Column(String(32), nullable=False)
    contract_type = Column(String(16), nullable=False)  # MULTUP or MULTDOWN for current execution
    stake = Column(Float, nullable=False)
    duration = Column(Integer, nullable=False)  # Zero for open-ended multiplier contracts
    duration_unit = Column(String(8), default="m")  # "open" for multiplier contracts
    
    # Grid context
    grid_level = Column(Integer)  # Which grid level triggered this (-5, -3, 0, +2, etc.)
    grid_direction = Column(String(5))  # ABOVE or BELOW
    
    # Execution state
    status = Column(Enum(OrderStatus), nullable=False, default=OrderStatus.PENDING)
    
    # Broker references
    deriv_contract_id = Column(BigInteger, index=True)  # From Deriv proposal_open_contract
    buy_price = Column(Float)  # Price paid for the contract
    
    # Timing
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    submitted_at = Column(DateTime(timezone=True))
    confirmed_at = Column(DateTime(timezone=True))
    settled_at = Column(DateTime(timezone=True))
    
    # Settlement
    payout = Column(Float)
    profit = Column(Float)  # payout - stake
    
    # Error tracking
    error_message = Column(Text)
    submission_attempts = Column(Integer, default=0)
    
    account = relationship("BrokerAccount", back_populates="orders")
    contracts = relationship("Contract", back_populates="order")
    
    __table_args__ = (
        Index("idx_order_status", "status"),
        Index("idx_order_account_status", "account_id", "status"),
        Index("idx_order_settled", "settled_at"),
    )


class Contract(Base):
    """
    Tracks individual Deriv contracts through their lifecycle.
    Separate from Order to handle cases where we discover contracts
    during reconciliation that we didn't originate.
    """
    __tablename__ = "contracts"
    
    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(Integer, ForeignKey("broker_accounts.id"), nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)  # NULL if discovered during reconciliation
    
    deriv_contract_id = Column(BigInteger, unique=True, nullable=False, index=True)
    
    symbol = Column(String(32), nullable=False)
    contract_type = Column(String(16), nullable=False)
    stake = Column(Float, nullable=False)
    buy_price = Column(Float)
    
    # Lifecycle
    is_open = Column(Boolean, default=True)
    entry_tick = Column(JSON)  # {epoch, quote}
    exit_tick = Column(JSON)   # {epoch, quote}
    
    # Outcome
    status = Column(String(16), default="open")  # open, won, lost, expired, sold
    payout = Column(Float)
    profit = Column(Float)
    
    opened_at = Column(DateTime(timezone=True), server_default=func.now())
    closed_at = Column(DateTime(timezone=True))
    
    account = relationship("BrokerAccount", back_populates="contracts")
    order = relationship("Order", back_populates="contracts")


class RiskEvent(Base):
    """Correction #4: Persistent risk events for audit trail."""
    __tablename__ = "risk_events"
    
    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(Integer, ForeignKey("broker_accounts.id"), nullable=False)
    
    event_type = Column(Enum(RiskEventType), nullable=False)
    severity = Column(String(16), nullable=False)  # INFO, WARNING, CRITICAL
    
    # Context
    current_balance = Column(Float)
    daily_pnl = Column(Float)
    open_contracts_count = Column(Integer)
    total_exposure = Column(Float)
    
    message = Column(Text, nullable=False)
    details = Column(JSON)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    resolved_at = Column(DateTime(timezone=True))
    
    __table_args__ = (
        Index("idx_risk_event_type", "event_type"),
        Index("idx_risk_event_created", "created_at"),
    )


class DailyTradingState(Base):
    """
    Correction #4: Persistent daily state for circuit breaker.
    Tracks start-of-day balance, realized PnL, and drawdown.
    Reset at configured timezone (UTC by default).
    """
    __tablename__ = "daily_trading_states"
    
    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(Integer, ForeignKey("broker_accounts.id"), nullable=False, unique=True)
    
    # Daily tracking
    trading_date = Column(DateTime(timezone=True), nullable=False)
    start_of_day_balance = Column(Float, nullable=False)
    current_balance = Column(Float, nullable=False)
    
    # PnL
    realized_pnl = Column(Float, default=0.0)
    unrealized_pnl = Column(Float, default=0.0)
    total_pnl = Column(Float, default=0.0)
    
    # Activity
    total_trades = Column(Integer, default=0)
    winning_trades = Column(Integer, default=0)
    losing_trades = Column(Integer, default=0)
    
    # Circuit breaker
    is_breaker_tripped = Column(Boolean, default=False)
    breaker_tripped_at = Column(DateTime(timezone=True))
    breaker_reason = Column(String(255))
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class GridConfiguration(Base):
    """Persistent strategy and grid parameters per symbol."""
    __tablename__ = "grid_configurations"
    
    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(Integer, ForeignKey("broker_accounts.id"), nullable=False)
    
    symbol = Column(String(32), nullable=False)
    is_active = Column(Boolean, default=False)
    strategy_key = Column(String(32), nullable=False, default="legacy_grid", server_default="legacy_grid")
    
    # Grid parameters
    anchor_price = Column(Float)  # Center of the grid (NULL = use current price)
    levels_per_side = Column(Integer, nullable=False, default=10)
    spacing_pips = Column(Float, nullable=False, default=5.0)
    contract_duration = Column(Integer, default=5)  # minutes
    stake_per_contract = Column(Float, nullable=False, default=1.0)
    
    # Direction
    trade_above = Column(Boolean, default=True)   # PUT when price hits level above
    trade_below = Column(Boolean, default=True)   # CALL when price hits level below
    
    # State
    current_price = Column(Float)
    last_anchor_update = Column(DateTime(timezone=True))
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    __table_args__ = (
        Index("idx_grid_account_symbol", "account_id", "symbol", unique=True),
    )


class AuditLog(Base):
    """Correction #9: Audit trail of all operator and system actions."""
    __tablename__ = "audit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    account_id = Column(Integer, ForeignKey("broker_accounts.id"), nullable=True)
    
    action = Column(Enum(AuditAction), nullable=False)
    description = Column(Text, nullable=False)
    
    # Before/after state for configuration changes
    previous_state = Column(JSON)
    new_state = Column(JSON)
    
    ip_address = Column(String(45))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    user = relationship("User", back_populates="audit_logs")
    
    __table_args__ = (
        Index("idx_audit_created", "created_at"),
        Index("idx_audit_action", "action"),
    )


class TickData(Base):
    """Recent tick data for stale-feed detection and warm-up."""
    __tablename__ = "tick_data"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    symbol = Column(String(32), nullable=False, index=True)
    epoch = Column(BigInteger, nullable=False)
    quote = Column(Float, nullable=False)
    
    received_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (
        Index("idx_tick_symbol_epoch", "symbol", "epoch"),
    )
