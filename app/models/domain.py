"""Relational SQLAlchemy models and domain dataclasses for the Forex Trading Platform."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    JSON,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AccountModel(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    broker = Column(String(64), nullable=False, default="MetaQuotes-MT5")
    account_number = Column(String(64), nullable=False, default="10049281")
    environment = Column(String(16), nullable=False, default="DEMO")
    balance = Column(Float, nullable=False, default=100000.0)
    initial_balance = Column(Float, nullable=False, default=100000.0)
    high_water_mark = Column(Float, nullable=False, default=100000.0)
    starting_daily_equity = Column(Float, nullable=False, default=100000.0)
    equity = Column(Float, nullable=False, default=100000.0)
    margin = Column(Float, nullable=False, default=0.0)
    free_margin = Column(Float, nullable=False, default=100000.0)
    currency = Column(String(8), nullable=False, default="USD")
    emergency_stop = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=_utc_now)
    updated_at = Column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now)


class SymbolModel(Base):
    __tablename__ = "symbols"

    canonical_symbol = Column(String(16), primary_key=True)
    broker_symbol = Column(String(32), nullable=False)
    base_currency = Column(String(8), nullable=False)
    quote_currency = Column(String(8), nullable=False)
    digits = Column(Integer, nullable=False, default=5)
    point = Column(Float, nullable=False, default=0.00001)
    tick_size = Column(Float, nullable=False, default=0.00001)
    tick_value = Column(Float, nullable=False, default=1.0)
    min_volume = Column(Float, nullable=False, default=0.01)
    max_volume = Column(Float, nullable=False, default=100.0)
    volume_step = Column(Float, nullable=False, default=0.01)
    enabled = Column(Boolean, nullable=False, default=True)


class BotModel(Base):
    __tablename__ = "bots"

    id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=False)
    strategy = Column(String(64), nullable=False)
    strategy_version = Column(String(32), nullable=False, default="1.0.0")
    config_version = Column(Integer, nullable=False, default=1)
    symbol = Column(String(16), nullable=False)
    timeframe = Column(String(8), nullable=False, default="H1")
    environment = Column(String(16), nullable=False, default="DEMO")
    status = Column(String(32), nullable=False, default="CREATED")
    configuration = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utc_now)
    updated_at = Column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now)


class StrategyModel(Base):
    __tablename__ = "strategies"

    id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=False)
    version = Column(String(32), nullable=False, default="1.0.0")
    configuration = Column(JSON, nullable=False, default=dict)
    enabled = Column(Boolean, nullable=False, default=True)


class SignalModel(Base):
    __tablename__ = "signals"

    id = Column(String(64), primary_key=True)
    bot_id = Column(String(64), nullable=False)
    symbol = Column(String(16), nullable=False)
    direction = Column(String(16), nullable=False)
    price = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    timestamp = Column(DateTime(timezone=True), default=_utc_now)
    reason = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="CREATED")


class OrderModel(Base):
    __tablename__ = "orders"

    id = Column(String(64), primary_key=True)
    execution_request_id = Column(String(64), unique=True, nullable=False)
    bot_id = Column(String(64), nullable=False)
    signal_id = Column(String(64), nullable=False)
    broker_order_id = Column(String(64), nullable=True)
    symbol = Column(String(16), nullable=False)
    side = Column(String(16), nullable=False)
    volume = Column(Float, nullable=False)
    price = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    status = Column(String(32), nullable=False, default="CREATED")
    environment = Column(String(16), nullable=False, default="DEMO")
    created_at = Column(DateTime(timezone=True), default=_utc_now)
    updated_at = Column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now)


class PositionModel(Base):
    __tablename__ = "positions"

    id = Column(String(64), primary_key=True)
    broker_position_id = Column(String(64), nullable=False)
    bot_id = Column(String(64), nullable=True)
    strategy = Column(String(64), nullable=True)
    config_version = Column(Integer, nullable=False, default=1)
    symbol = Column(String(16), nullable=False)
    side = Column(String(16), nullable=False)
    volume = Column(Float, nullable=False)
    entry_price = Column(Float, nullable=False)
    current_price = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    unrealized_pnl = Column(Float, nullable=False, default=0.0)
    environment = Column(String(16), nullable=False, default="DEMO")
    opened_at = Column(DateTime(timezone=True), default=_utc_now)
    updated_at = Column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now)


class TradeModel(Base):
    __tablename__ = "trades"

    id = Column(String(64), primary_key=True)
    bot = Column(String(64), nullable=False)
    strategy = Column(String(64), nullable=False)
    config_version = Column(Integer, nullable=False, default=1)
    symbol = Column(String(16), nullable=False)
    timeframe = Column(String(16), nullable=False, default="H1")
    direction = Column(String(16), nullable=False)
    entry = Column(Float, nullable=False)
    exit = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    volume = Column(Float, nullable=False)
    pnl = Column(Float, nullable=False)
    commission = Column(Float, nullable=False, default=0.0)
    swap = Column(Float, nullable=False, default=0.0)
    duration = Column(Integer, nullable=False, default=0)
    reason = Column(Text, nullable=True)
    market_session = Column(String(32), nullable=True)
    risk_at_entry = Column(Float, nullable=True)
    account_equity_at_entry = Column(Float, nullable=True)
    environment = Column(String(16), nullable=False, default="DEMO")
    notes = Column(Text, nullable=True)
    tags = Column(String(256), nullable=True)
    timestamp = Column(DateTime(timezone=True), default=_utc_now)


class RiskEventModel(Base):
    __tablename__ = "risk_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    bot_id = Column(String(64), nullable=True)
    symbol = Column(String(16), nullable=True)
    rule_name = Column(String(64), nullable=False)
    decision = Column(String(32), nullable=False)
    reason = Column(Text, nullable=False)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utc_now)


class AuditLogModel(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    category = Column(String(32), nullable=False)
    severity = Column(String(16), nullable=False)
    subsystem = Column(String(64), nullable=False)
    action = Column(Text, nullable=False)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utc_now)


def init_db(database_url: str = "sqlite:///:memory:"):
    engine = create_engine(database_url, future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return engine, SessionLocal
