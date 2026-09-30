"""Configuration and environment modes for the Personal Forex Trading Platform."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from typing import List


class EnvironmentMode(str, Enum):
    BACKTEST = "BACKTEST"
    PAPER = "PAPER"
    DEMO = "DEMO"
    LIVE = "LIVE"


class BotStatus(str, Enum):
    CREATED = "CREATED"
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPING = "STOPPING"
    ERROR = "ERROR"
    EMERGENCY_STOP = "EMERGENCY_STOP"


class OrderState(str, Enum):
    CREATED = "CREATED"
    VALIDATING = "VALIDATING"
    REJECTED = "REJECTED"
    SUBMITTED = "SUBMITTED"
    ACCEPTED = "ACCEPTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    MODIFIED = "MODIFIED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


class SignalDirection(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    EXIT = "EXIT"
    HOLD = "HOLD"


class MarketSession(str, Enum):
    ASIAN = "ASIAN"
    LONDON = "LONDON"
    NEW_YORK = "NEW_YORK"
    LONDON_NY_OVERLAP = "LONDON_NY_OVERLAP"
    ALL = "ALL"


SUPPORTED_TIMEFRAMES: List[str] = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]


@dataclass
class GlobalRiskConfig:
    max_risk_per_trade_pct: float = float(os.getenv("GLOBAL_MAX_RISK_PER_TRADE_PCT", "1.0"))
    max_daily_loss_pct: float = float(os.getenv("GLOBAL_MAX_DAILY_LOSS_PCT", "3.0"))
    max_drawdown_pct: float = float(os.getenv("GLOBAL_MAX_DRAWDOWN_PCT", "10.0"))
    max_open_positions: int = int(os.getenv("GLOBAL_MAX_OPEN_POSITIONS", "8"))
    max_positions_per_symbol: int = int(os.getenv("GLOBAL_MAX_POSITIONS_PER_SYMBOL", "2"))
    max_symbol_exposure_pct: float = float(os.getenv("GLOBAL_MAX_SYMBOL_EXPOSURE_PCT", "15.0"))
    max_currency_exposure_pct: float = float(os.getenv("GLOBAL_MAX_CURRENCY_EXPOSURE_PCT", "25.0"))
    min_free_margin_pct: float = float(os.getenv("GLOBAL_MIN_FREE_MARGIN_PCT", "150.0"))
    min_account_margin_usd: float = 200.0
    max_lot_size: float = float(os.getenv("GLOBAL_MAX_LOT_SIZE", "10.0"))
    default_max_spread_pips: float = float(os.getenv("GLOBAL_DEFAULT_MAX_SPREAD_PIPS", "2.5"))
    stale_tick_threshold_seconds: int = int(os.getenv("STALE_TICK_THRESHOLD_SECONDS", "30"))
    require_stop_loss: bool = True
    min_stop_distance_pips: float = 2.0


@dataclass
class PlatformConfig:
    database_url: str = field(
        default_factory=lambda: os.getenv("SQLITE_FALLBACK_URL", "sqlite:///:memory:")
    )
    environment: EnvironmentMode = field(
        default_factory=lambda: EnvironmentMode(
            os.getenv("TRADING_ENVIRONMENT", "DEMO").upper()
            if os.getenv("TRADING_ENVIRONMENT", "DEMO").upper() != "LIVE"
            else "DEMO"  # Never default to LIVE on startup without explicit unlock
        )
    )
    allow_live_trading: bool = field(
        default_factory=lambda: os.getenv("ALLOW_LIVE_TRADING", "false").lower() == "true"
    )
    live_confirmation_token: str = field(
        default_factory=lambda: os.getenv("LIVE_CONFIRMATION_TOKEN", "")
    )
    mt5_terminal_path: str = field(
        default_factory=lambda: os.getenv("MT5_TERMINAL_PATH", "")
    )
    mt5_server: str = field(
        default_factory=lambda: os.getenv("MT5_SERVER", "MetaQuotes-Demo")
    )
    mt5_symbol_suffix: str = field(
        default_factory=lambda: os.getenv("MT5_SYMBOL_SUFFIX", "")
    )
    risk: GlobalRiskConfig = field(default_factory=GlobalRiskConfig)
