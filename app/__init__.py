"""Flask application factory for the Personal Forex Trading Platform."""
from __future__ import annotations

from flask import Flask
from app.api.routes import create_api_blueprint
from app.execution.engine import ExecutionEngine
from app.mt5.adapter import MT5Adapter
from app.mt5.symbols import SymbolRegistry
from app.risk.engine import RiskEngine
from app.services.bot_manager import BotManager
from app.services.market_data import MarketDataService


def create_app() -> Flask:
    flask_app = Flask(__name__)
    symbols = SymbolRegistry()
    adapter = MT5Adapter(symbol_registry=symbols, environment="DEMO")
    adapter.connect()
    market_data = MarketDataService(adapter=adapter)
    risk_engine = RiskEngine(symbol_registry=symbols)
    execution_engine = ExecutionEngine(adapter=adapter, risk_engine=risk_engine)
    bot_manager = BotManager(
        adapter=adapter,
        market_data=market_data,
        risk_engine=risk_engine,
        execution_engine=execution_engine,
    )

    flask_app.config["FOREX_COMPONENTS"] = {
        "symbols": symbols,
        "adapter": adapter,
        "market_data": market_data,
        "risk_engine": risk_engine,
        "execution_engine": execution_engine,
        "bot_manager": bot_manager,
    }

    bp = create_api_blueprint(
        adapter=adapter,
        market_data=market_data,
        risk_engine=risk_engine,
        execution_engine=execution_engine,
        bot_manager=bot_manager,
    )
    flask_app.register_blueprint(bp)
    return flask_app
