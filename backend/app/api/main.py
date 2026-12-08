"""Local API and single-process trading engine for the demo dashboard.

The engine runs in this API process, so keep this service local-only and run a
single backend instance for each configured demo account.
"""
import asyncio
import logging
from typing import List, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from cryptography.fernet import Fernet
import aiohttp

from app.core.config import settings
from app.trading.engine import TradingEngine
from app.trading.broker import DerivAPIError
from app.models.models import BrokerAccount, AccountMode
from app.db.init_db import ensure_strategy_key_column
from app.trading.strategy import BOOM_SYMBOL, BOOM_STRATEGY_KEY, BOOM_STRATEGY_NAME
from app.api.control_security import (
    ALLOWED_BROWSER_ORIGINS,
    is_trusted_control_request,
)

logging.basicConfig(level=settings.LOG_LEVEL)
logger = logging.getLogger(__name__)

# Database
engine = create_async_engine(settings.DATABASE_URL, echo=settings.DEBUG)
async_session_factory = async_sessionmaker(engine, expire_on_commit=False)

# Trading engine (single instance per process)
trading_engine: Optional[TradingEngine] = None


class StartBotRequest(BaseModel):
    api_token: str = Field(min_length=1, max_length=512)
    deriv_account_id: str = Field(min_length=1, max_length=64)


class ResolveUnknownOrderRequest(BaseModel):
    contract_id: Optional[int] = Field(default=None, gt=0)
    confirmed_not_executed: bool = False

# WebSocket connections for dashboard
active_connections: list[WebSocket] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle management."""
    global trading_engine
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    async with engine.begin() as conn:
        await conn.run_sync(ensure_strategy_key_column)
    async with async_session_factory() as db:
        account = await db.scalar(
            select(BrokerAccount).where(
                BrokerAccount.is_active.is_(True),
                BrokerAccount.is_trading_enabled.is_(True),
                BrokerAccount.account_mode == AccountMode.DEMO,
            ).order_by(BrokerAccount.id.desc())
        )
        saved = (account.id, account.account_id, account.api_token_encrypted) if account else None
    if saved:
        account_id, deriv_account_id, encrypted_token = saved
        try:
            token = Fernet(settings.FERNET_KEY.encode()).decrypt(encrypted_token.encode()).decode()
            trading_engine = TradingEngine(account_id=account_id, db_session_factory=async_session_factory)
            await trading_engine.start(token, deriv_account_id)
            logger.info("Resumed previously activated demo bot")
        except Exception:
            logger.exception("Could not resume activated demo bot; entries remain disabled")
            try:
                async with async_session_factory() as db:
                    failed_account = await db.get(BrokerAccount, account_id)
                    if failed_account:
                        failed_account.is_trading_enabled = False
                        await db.commit()
            except Exception:
                logger.exception("Could not clear demo activation after startup failure")
            try:
                if trading_engine and trading_engine.broker:
                    await trading_engine.broker.disconnect()
            except Exception:
                logger.exception("Could not close failed demo engine connection")
            finally:
                trading_engine = None
    yield
    # Shutdown
    if trading_engine and trading_engine.is_running:
        await trading_engine.stop(preserve_activation=True)
    await engine.dispose()
    logger.info("Application shutdown complete")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-Local-Control"],
)


@app.middleware("http")
async def reject_cross_origin_controls(request: Request, call_next):
    """Block browser-originated writes from sites other than the local dashboard."""
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if not is_trusted_control_request(
            request.headers.get("origin"),
            request.headers.get("x-local-control"),
        ):
            return JSONResponse(status_code=403, content={"detail": "Untrusted dashboard control request"})
    return await call_next(request)


# ── Dependencies ─────────────────────────────────────────────────────────

async def get_db():
    async with async_session_factory() as session:
        yield session


# ── REST Endpoints ───────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running"
    }


@app.get("/api/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "engine_running": trading_engine.is_running if trading_engine else False,
        "trading_active": trading_engine.is_trading_active if trading_engine else False
    }


@app.get("/api/market/boom1000")
async def boom1000_market():
    """Describe the fixed BOOM1000 multiplier market used by this bot."""
    return {
        "symbol": BOOM_SYMBOL,
        "name": "Boom 1000 Index",
        "product": "Multipliers",
        "contract_types": ["MULTUP", "MULTDOWN"],
        "strategy_key": BOOM_STRATEGY_KEY,
        "strategy_name": BOOM_STRATEGY_NAME,
        "timeframes": ["15m", "1h", "4h"],
        "signal_source": "live ticks",
        "stake": settings.BOOM_DEFAULT_STAKE,
        "multiplier": settings.BOOM_MULTIPLIER,
        "stop_loss_usd": settings.BOOM_STOP_LOSS_USD,
        "take_profit_usd": settings.BOOM_TAKE_PROFIT_USD,
        "max_open_positions": settings.MAX_OPEN_CONTRACTS,
    }


@app.post("/api/bot/start")
async def start_bot(request: StartBotRequest):
    """Start the trading engine."""
    global trading_engine
    
    if trading_engine and trading_engine.is_running:
        raise HTTPException(status_code=400, detail="Bot is already running")
    
    trading_engine = TradingEngine(account_id=None, db_session_factory=async_session_factory)
    
    try:
        await trading_engine.start(
            request.api_token,
            request.deriv_account_id,
        )
        if trading_engine.broker and not trading_engine.broker.is_reconciled:
            return {
                "status": "recovery_required",
                "message": "Bot connected; resolve the ambiguous order before new trading can resume.",
            }
        return {"status": "started", "message": "Demo bot is active and trading autonomously"}
    except Exception as exc:
        logger.exception("Failed to start demo bot")
        failed_engine = trading_engine
        try:
            if failed_engine.account_id is not None:
                async with async_session_factory() as db:
                    failed_account = await db.get(BrokerAccount, failed_engine.account_id)
                    if failed_account:
                        failed_account.is_trading_enabled = False
                        await db.commit()
        except Exception:
            logger.exception("Could not clear demo activation after startup failure")
        finally:
            try:
                if failed_engine.broker:
                    await failed_engine.broker.disconnect()
            except Exception:
                logger.exception("Could not close Deriv connection after startup failure")
            trading_engine = None

        if isinstance(exc, DerivAPIError):
            if exc.code == "AccountNotFound":
                detail = "Deriv could not find that Options account ID. Enter the demo Options account ID from Deriv (usually starts with DOT), not a legacy login ID."
            elif exc.status == 401 or exc.code in {"Unauthorized", "AuthenticationError"}:
                detail = "Deriv authentication failed. Check the token and confirm it has trade permission."
            elif exc.status == 403 or exc.code in {"AccessDenied", "UnauthorizedAccess"}:
                detail = "Deriv denied access. Confirm the token has trade permission and the configured app ID matches its token type."
            elif exc.code == "ContractBuyValidationError":
                detail = "Deriv rejected the contract settings. For Boom 1000, use a 100, 200, 300, 400, or 500 multiplier and verify stake and stop/take settings."
            else:
                suffix = f" ({exc.code})" if exc.code else ""
                detail = f"Deriv rejected the request (HTTP {exc.status}{suffix}). Check the account ID and token permissions."
        elif isinstance(exc, (aiohttp.ClientError, asyncio.TimeoutError, ConnectionError, OSError)):
            detail = "Could not reach Deriv. Check the internet connection and DERIV_REST_URL, then try again."
        elif isinstance(exc, SQLAlchemyError):
            detail = "Deriv connected, but the Supabase database operation failed. Check DATABASE_URL and database availability."
        else:
            detail = "Could not initialize the demo bot. See the backend log for the startup error."
        raise HTTPException(status_code=400, detail=detail) from exc


@app.post("/api/bot/stop")
async def stop_bot():
    """Stop the trading engine."""
    global trading_engine
    
    if not trading_engine or not trading_engine.is_running:
        raise HTTPException(status_code=400, detail="Bot is not running")
    
    await trading_engine.stop()
    trading_engine = None
    return {"status": "stopped", "message": "Trading engine stopped"}


@app.post("/api/bot/enable-trading")
async def enable_trading(enabled: bool = True):
    """Enable or disable trading (pause/resume)."""
    if not trading_engine or not trading_engine.is_running:
        raise HTTPException(status_code=400, detail="Bot is not running")
    
    result = await trading_engine.enable_trading(enabled)
    if result:
        return {"status": "ok", "trading_active": enabled}
    raise HTTPException(status_code=400, detail="Cannot change trading state (not reconciled)")


@app.get("/api/bot/status")
async def bot_status():
    """Get current bot status."""
    if not trading_engine or not trading_engine.is_running:
        return {"status": "stopped"}
    
    return trading_engine.get_engine_status()


@app.get("/api/risk/summary")
async def risk_summary(db: AsyncSession = Depends(get_db)):
    """Get current risk state summary."""
    if not trading_engine or not trading_engine.is_running:
        return {"status": "stopped"}
    
    return await trading_engine.risk_engine.get_risk_summary(db)


@app.post("/api/risk/reset-breaker")
async def reset_circuit_breaker(user_id: int = 1):
    """Reset the circuit breaker (audited action)."""
    if not trading_engine or not trading_engine.is_running:
        raise HTTPException(status_code=400, detail="Bot is not running")
    
    async with async_session_factory() as db:
        result = await trading_engine.risk_engine.reset_circuit_breaker(db, user_id)
    
    if result:
        return {"status": "ok", "message": "Circuit breaker reset"}
    raise HTTPException(status_code=400, detail="Failed to reset circuit breaker")


@app.get("/api/orders/recent")
async def recent_orders(limit: int = 20, db: AsyncSession = Depends(get_db)):
    """Get recent orders."""
    from sqlalchemy import select
    from app.models.models import Order
    
    result = await db.execute(
        select(Order)
        .where(Order.account_id == (trading_engine.account_id if trading_engine else -1))
        .order_by(Order.created_at.desc())
        .limit(limit)
    )
    orders = result.scalars().all()
    
    return [
        {
            "id": o.id,
            "correlation_id": o.correlation_id,
            "symbol": o.symbol,
            "contract_type": o.contract_type,
            "stake": o.stake,
            "status": o.status.value if o.status else None,
            "grid_level": o.grid_level,
            "profit": o.profit,
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "settled_at": o.settled_at.isoformat() if o.settled_at else None
        }
        for o in orders
    ]


@app.get("/api/orders/unresolved")
async def unresolved_orders(db: AsyncSession = Depends(get_db)):
    """List pending submissions that block safe automated trading."""
    if not trading_engine or not trading_engine.is_running:
        return []
    from sqlalchemy import select
    from app.models.models import Order, OrderStatus

    result = await db.execute(
        select(Order)
        .where(
            Order.account_id == trading_engine.account_id,
            Order.status.in_([OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.UNKNOWN]),
            Order.deriv_contract_id.is_(None),
        )
        .order_by(Order.created_at.asc())
    )
    return [
        {
            "id": order.id,
            "symbol": order.symbol,
            "contract_type": order.contract_type,
            "stake": order.stake,
            "duration": order.duration,
            "duration_unit": order.duration_unit,
            "created_at": order.created_at.isoformat() if order.created_at else None,
            "error_message": order.error_message,
        }
        for order in result.scalars().all()
    ]


@app.post("/api/orders/{order_id}/resolve")
async def resolve_unknown_order(order_id: int, request: ResolveUnknownOrderRequest):
    """Resolve an ambiguous order after the operator checks Deriv account history."""
    if not trading_engine or not trading_engine.is_running:
        raise HTTPException(status_code=400, detail="Connect the demo bot before recovering an order")
    try:
        return await trading_engine.resolve_unknown_order(
            order_id=order_id,
            contract_id=request.contract_id,
            confirmed_not_executed=request.confirmed_not_executed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# ── WebSocket for Dashboard ─────────────────────────────────────────────

@app.websocket("/ws/dashboard")
async def dashboard_websocket(websocket: WebSocket):
    """Real-time telemetry stream for dashboard."""
    origin = websocket.headers.get("origin")
    if origin not in ALLOWED_BROWSER_ORIGINS:
        await websocket.close(code=1008, reason="Untrusted request origin")
        return
    await websocket.accept()
    active_connections.append(websocket)
    
    logger.info(f"Dashboard client connected ({len(active_connections)} total)")
    
    try:
        while True:
            # Receive client messages (commands, etc.)
            data = await websocket.receive_text()
            
            # Handle client commands
            # For now, just echo status
            if trading_engine and trading_engine.is_running:
                status = trading_engine.get_engine_status()
                await websocket.send_json({"type": "status", "data": status})
    
    except WebSocketDisconnect:
        active_connections.remove(websocket)
        logger.info(f"Dashboard client disconnected ({len(active_connections)} total)")


async def broadcast_telemetry(data: dict):
    """Broadcast data to all connected dashboard clients."""
    disconnected = []
    for connection in active_connections:
        try:
            await connection.send_json(data)
        except Exception:
            disconnected.append(connection)
    
    for conn in disconnected:
        active_connections.remove(conn)
