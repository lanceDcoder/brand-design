"""Flask REST API routes for the Personal Forex Trading Platform."""
from __future__ import annotations

from dataclasses import asdict
from flask import Blueprint, jsonify, request
from app.backtesting.engine import BacktestConfig, BacktestEngine, compute_performance_analytics
from app.execution.engine import ExecutionEngine
from app.mt5.adapter import MT5Adapter
from app.mt5.symbols import SymbolRegistry
from app.risk.engine import RiskEngine
from app.services.bot_manager import BotManager
from app.services.market_data import MarketDataService
from app.strategies.registry import strategy_registry
from app.utils.logging import log_store


def create_api_blueprint(
    adapter: MT5Adapter,
    market_data: MarketDataService,
    risk_engine: RiskEngine,
    execution_engine: ExecutionEngine,
    bot_manager: BotManager,
) -> Blueprint:
    bp = Blueprint("api", __name__, url_prefix="/api")

    @bp.route("/health", methods=["GET"])
    def health():
        return jsonify({
            "ok": True,
            "status": "HEALTHY",
            "mt5_connected": adapter.connected,
            "environment": adapter.environment,
            "emergency_stop": risk_engine.emergency_stop_active,
        })

    @bp.route("/account", methods=["GET"])
    def account():
        if not adapter.connected:
            adapter.connect()
        info = adapter.get_account_info()
        return jsonify(asdict(info))

    @bp.route("/markets", methods=["GET"])
    def markets():
        if not adapter.connected:
            adapter.connect()
        items = []
        for spec in adapter.symbols.list_all(enabled_only=True):
            tick = adapter.get_tick(spec.canonical_symbol)
            items.append({
                "canonical_symbol": spec.canonical_symbol,
                "broker_symbol": spec.broker_symbol,
                "base_currency": spec.base_currency,
                "quote_currency": spec.quote_currency,
                "category": spec.category,
                "bid": tick.bid,
                "ask": tick.ask,
                "spread_pips": tick.spread_pips,
                "digits": spec.digits,
            })
        return jsonify({"markets": items})

    @bp.route("/positions", methods=["GET"])
    def positions():
        all_pos = list(execution_engine.internal_positions.values()) + list(execution_engine.paper_positions.values())
        return jsonify({"positions": all_pos})

    @bp.route("/orders", methods=["GET"])
    def orders():
        return jsonify({
            "orders": [
                {
                    "order_id": o.order_id,
                    "broker_order_id": o.broker_order_id,
                    "bot_id": o.bot_id,
                    "symbol": o.symbol,
                    "side": o.side,
                    "volume": o.volume,
                    "price": o.price,
                    "stop_loss": o.stop_loss,
                    "take_profit": o.take_profit,
                    "status": o.status.value,
                    "environment": o.environment,
                }
                for o in execution_engine.orders.values()
            ]
        })

    @bp.route("/trades", methods=["GET"])
    def trades():
        return jsonify({"trades": execution_engine.trade_journal})

    @bp.route("/bots", methods=["GET", "POST"])
    def bots():
        if request.method == "GET":
            return jsonify({
                "bots": [
                    {
                        "bot_id": b.bot_id,
                        "name": b.name,
                        "strategy": b.strategy_code,
                        "symbol": b.symbol,
                        "timeframe": b.timeframe,
                        "environment": b.environment,
                        "status": b.status.value,
                        "config_version": b.config_version,
                        "risk_per_trade_pct": b.risk_per_trade_pct,
                        "last_signal": b.last_signal,
                    }
                    for b in bot_manager.bots.values()
                ]
            })
        payload = request.get_json(force=True) or {}
        try:
            bot = bot_manager.create_bot(
                name=payload.get("name", ""),
                strategy_code=payload.get("strategy", "TREND_FOLLOWING"),
                symbol=payload.get("symbol", "EURUSD"),
                timeframe=payload.get("timeframe", "H1"),
                environment=payload.get("environment", "DEMO"),
                strategy_config=payload.get("strategy_config"),
                risk_per_trade_pct=float(payload.get("risk_per_trade_pct", 0.5)),
                max_positions=int(payload.get("max_positions", 2)),
            )
            return jsonify({"bot_id": bot.bot_id, "status": bot.status.value, "config_version": bot.config_version}), 201
        except (ValueError, PermissionError) as exc:
            return jsonify({"error": str(exc)}), 400

    @bp.route("/bots/<bot_id>", methods=["PUT"])
    def update_bot(bot_id: str):
        payload = request.get_json(force=True) or {}
        try:
            bot = bot_manager.update_bot(bot_id, payload)
            return jsonify({"bot_id": bot.bot_id, "config_version": bot.config_version})
        except (KeyError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

    @bp.route("/bots/<bot_id>/start", methods=["POST"])
    def start_bot(bot_id: str):
        try:
            bot = bot_manager.start_bot(bot_id)
            return jsonify({"bot_id": bot.bot_id, "status": bot.status.value})
        except Exception as exc:
            return jsonify({"error": str(exc)}), 400

    @bp.route("/bots/<bot_id>/stop", methods=["POST"])
    def stop_bot(bot_id: str):
        bot = bot_manager.stop_bot(bot_id)
        return jsonify({"bot_id": bot.bot_id, "status": bot.status.value})

    @bp.route("/bots/<bot_id>/pause", methods=["POST"])
    def pause_bot(bot_id: str):
        bot = bot_manager.pause_bot(bot_id)
        return jsonify({"bot_id": bot.bot_id, "status": bot.status.value})

    @bp.route("/bots/<bot_id>/resume", methods=["POST"])
    def resume_bot(bot_id: str):
        try:
            bot = bot_manager.resume_bot(bot_id)
            return jsonify({"bot_id": bot.bot_id, "status": bot.status.value})
        except Exception as exc:
            return jsonify({"error": str(exc)}), 400

    @bp.route("/strategies", methods=["GET"])
    def strategies():
        return jsonify({"strategies": strategy_registry.list_metadata()})

    @bp.route("/performance", methods=["GET"])
    def performance():
        metrics = compute_performance_analytics(execution_engine.trade_journal, adapter.balance)
        return jsonify(metrics)

    @bp.route("/risk", methods=["GET"])
    def risk():
        all_pos = list(execution_engine.internal_positions.values()) + list(execution_engine.paper_positions.values())
        exposure = risk_engine.exposure_calc.calculate(all_pos, adapter.equity)
        return jsonify({
            "emergency_stop": risk_engine.emergency_stop_active,
            "trading_disabled_by_drawdown": risk_engine.trading_disabled_by_drawdown,
            "daily_loss_halted": risk_engine.daily_loss_halted,
            "live_mode_unlocked": risk_engine.live_mode_unlocked,
            "currency_exposure": exposure,
            "risk_events": risk_engine.risk_events[-50:],
        })

    @bp.route("/emergency-stop", methods=["POST"])
    def emergency_stop():
        payload = request.get_json(silent=True) or {}
        reason = payload.get("reason", "API Emergency Stop Activated")
        bot_manager.trigger_emergency_stop_all(reason)
        return jsonify({"emergency_stop": True, "reason": reason})

    @bp.route("/emergency-stop/reset", methods=["POST"])
    def emergency_stop_reset():
        payload = request.get_json(silent=True) or {}
        confirmation = payload.get("confirmation", "")
        try:
            risk_engine.reset_emergency_stop(confirmation)
            return jsonify({"emergency_stop": False})
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    return bp
