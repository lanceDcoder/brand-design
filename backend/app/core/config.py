"""Application configuration with security and operational settings."""
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Core application settings."""
    
    # Application
    APP_NAME: str = "Boom 1000 Breakout Bot"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost:5432/deriv_grid_bot"
    
    # Security
    SECRET_KEY: str = Field(..., description="Must be set via environment variable")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # Encryption for broker tokens
    FERNET_KEY: str = Field(..., description="Fernet encryption key for broker tokens")
    
    # Deriv API
    DERIV_REST_URL: str = "https://api.derivws.com"
    DERIV_APP_ID: str = Field(..., description="App ID registered with Deriv Developers")
    
    # Redis (for distributed locks and circuit breaker state)
    REDIS_URL: str = "redis://localhost:6379/0"
    
    # Trading - Safety First
    ALLOW_LIVE_TRADING: bool = False  # Must be explicitly enabled
    DEFAULT_ACCOUNT_MODE: str = "demo"  # demo | real
    
    # Risk Management
    MAX_DAILY_LOSS_USD: float = 100.0
    MAX_OPEN_CONTRACTS: int = 1001
    MAX_STAKE_PER_CONTRACT: float = 10.0
    MAX_TOTAL_EXPOSURE_USD: float = 500.0
    CIRCUIT_BREAKER_COOLDOWN_MINUTES: int = 30
    
    # Fixed BOOM1000 multiplier strategy. No symbol or strategy selector is exposed.
    BOOM_DEFAULT_STAKE: float = 1.0
    # The checked Deriv demo account accepts 100x through 500x in steps of 100.
    BOOM_MULTIPLIER: float = 100.0

    BOOM_STOP_LOSS_USD: float = 0.50
    BOOM_TAKE_PROFIT_USD: float = 1.00
    BOOM_BREAKOUT_LOOKBACK: int = 20
    BOOM_BREAKOUT_ATR_BUFFER: float = 0.10
    
    # Execution Safety
    RECONCILIATION_TIMEOUT_SECONDS: int = 30
    STALE_DATA_THRESHOLD_SECONDS: int = 10
    MAX_ORDER_SUBMISSION_ATTEMPTS: int = 3
    ORDER_CONFIRMATION_TIMEOUT_SECONDS: int = 5
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
