"""
FastAPI application - API server only, separate from trading workers.

Correction #7: API serving is separate from trading execution.
Trading workers run independently. The API only broadcasts telemetry.
"""
import asyncio
import logging
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.config import settings
from app.trading.engine import TradingEngine

logging.basicConfig(level=settings.LOG_LEVEL)
logger = logging.getLogger(__name__)

# Database
engine = create_async_engine(settings.DATABASE_URL, echo=settings.DEBUG)
async_session_factory = async_sessionmaker(engine, expire_on_commit=False)

# Trading engine (single instance per process)
trading_engine: Optional[TradingEngine] = None

# WebSocket connections for dashboard
active_connections: list[WebSocket] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle management."""
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    yield
    # Shutdown
    global trading_engine
    if trading_engine and trading_engine.is_running:
        await trading_engine.stop()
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
    allow_origins=["http://localhost:3000", "https://*.vercel.app"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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


@app.post("/api/bot/start")
async def start_bot(api_token: str):
    """Start the trading engine."""
    global trading_engine
    
    if trading_engine and trading_engine.is_running:
        raise HTTPException(status_code=400, detail="Bot is already running")
    
    # Create engine (use account_id=1 for MVP single-account)
    trading_engine = TradingEngine(account_id=1, db_session_factory=async_session_factory)
    
    try:
        await trading_engine.start(api_token)
        return {"status": "started", "message": "Trading engine started successfully"}
    except Exception as e:
        logger.error(f"Failed to start bot: {e}")
        raise HTTPException(status_code=500, detail=str(e))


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
        .where(Order.account_id == 1)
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


# ── WebSocket for Dashboard ─────────────────────────────────────────────

@app.websocket("/ws/dashboard")
async def dashboard_websocket(websocket: WebSocket):
    """Real-time telemetry stream for dashboard."""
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
