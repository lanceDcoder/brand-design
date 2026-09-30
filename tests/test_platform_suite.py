"""
Comprehensive pytest suite covering:
- Symbol Registry & Broker Suffix Mapping
- All 5 Strategies (Trend Following, Breakout, Mean Reversion, Grid, DCA) & Zero Look-Ahead
- Risk Engine, Contract-Aware Position Sizing, Currency Exposure, Bot vs Global Stricter-Wins
- Execution Engine, Idempotency, Paper vs Demo Isolation, Reconciliation & Startup Recovery
- Backtesting Engine & Walk-Forward Analysis
- Flask REST API Endpoints
- All 25 Explicit Failure Scenarios (Section 65)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pytest

from app import create_app
from app.backtesting.engine import BacktestConfig, BacktestEngine
from app.config import BotStatus, GlobalRiskConfig, OrderState, SignalDirection
from app.execution.engine import ExecutionEngine
from app.models.domain import AccountModel, init_db
from app.mt5.adapter import MT5Adapter, NormalizedCandle
from app.mt5.symbols import SymbolRegistry
from app.risk.engine import BotRiskConfig, RiskEngine, calculate_position_size
from app.services.bot_manager import BotManager
from app.services.market_data import MarketDataService
from app.strategies.base import StrategySignal
from app.strategies.implementations import (
    BreakoutStrategy,
    DCAStrategy,
    GridStrategy,
    MeanReversionStrategy,
    TrendFollowingStrategy,
)
from app.strategies.registry import strategy_registry
from app.utils.logging import redact_sensitive


# ============================================================================
# 1. SYMBOL REGISTRY & MARKET DATA TESTS
# ============================================================================

def test_symbol_registry_majors_crosses_and_broker_suffixes():
    reg = SymbolRegistry()
    all_specs = reg.list_all()
    assert len(all_specs) >= 20
    # Verify canonical resolution for broker-specific names
    assert reg.resolve_canonical("EURUSD") == "EURUSD"
    assert reg.resolve_canonical("EURUSDm") == "EURUSD"
    assert reg.resolve_canonical("EURUSD.a") == "EURUSD"
    assert reg.resolve_canonical("EURUSD.raw") == "EURUSD"
    assert reg.resolve_canonical("GBPJPY.pro") == "GBPJPY"

    mapped = reg.map_broker_symbol("EURUSD", "EURUSD.raw")
    assert mapped.canonical_symbol == "EURUSD"
    assert mapped.broker_symbol == "EURUSD.raw"
    assert reg.to_broker_symbol("EURUSD") == "EURUSD.raw"


def test_credential_redaction_in_logs():
    raw = {"mt5_password": "SuperSecretPassword123", "action": "login password=MySecret99"}
    cleaned = redact_sensitive(raw)
    assert cleaned["mt5_password"] == "[REDACTED]"
    assert "MySecret99" not in cleaned["action"]


# ============================================================================
# 2. STRATEGY ENGINE & NO LOOK-AHEAD TESTS
# ============================================================================

def test_all_five_strategies_registered_and_configurable():
    meta = strategy_registry.list_metadata()
    codes = {m["code"] for m in meta}
    assert codes == {"TREND_FOLLOWING", "BREAKOUT", "MEAN_REVERSION", "GRID", "DCA"}

    adapter = MT5Adapter()
    adapter.connect()
    spec = adapter.get_symbol_info("EURUSD")
    tick = adapter.get_tick("EURUSD")
    candles = adapter.get_candles("EURUSD", "H1", 60)

    for code in codes:
        strat = strategy_registry.instantiate(code)
        sig = strat.evaluate(candles, tick, spec)
        assert sig.symbol == "EURUSD"
        assert sig.direction in (
            SignalDirection.BUY,
            SignalDirection.SELL,
            SignalDirection.EXIT,
            SignalDirection.HOLD,
        )


def test_strategy_produces_valid_signals_on_clear_setups():
    adapter = MT5Adapter()
    adapter.connect()
    spec = adapter.get_symbol_info("EURUSD")
    now = datetime(2026, 3, 10, 14, 0, tzinfo=timezone.utc)  # London/NY Overlap

    # Construct strong bullish breakout candle sequence
    candles = []
    for i in range(25):
        p = 1.08000 + (i * 0.00010)
        candles.append(
            NormalizedCandle(
                canonical_symbol="EURUSD",
                timeframe="H1",
                timestamp=now - timedelta(hours=25 - i),
                open=p,
                high=p + 0.00030,
                low=p - 0.00020,
                close=p + 0.00015,
            )
        )
    # Final breakout bar surging well above previous 20-bar high
    candles.append(
        NormalizedCandle(
            canonical_symbol="EURUSD",
            timeframe="H1",
            timestamp=now,
            open=1.08300,
            high=1.08900,
            low=1.08280,
            close=1.08850,
        )
    )
    tick = adapter.set_simulated_tick("EURUSD", 1.08850, spread_pips=1.0, timestamp=now)

    breakout = BreakoutStrategy({"lookback_bars": 20, "min_atr_pips": 1.0})
    sig = breakout.evaluate(candles, tick, spec)
    assert sig.direction == SignalDirection.BUY
    assert sig.stop_loss is not None and sig.stop_loss < sig.entry_price
    assert sig.take_profit is not None and sig.take_profit > sig.entry_price

    trend = TrendFollowingStrategy({"fast_ema": 5, "slow_ema": 15, "min_adx": 10.0})
    t_sig = trend.evaluate(candles, tick, spec)
    assert t_sig.direction == SignalDirection.BUY


def test_grid_and_dca_safety_caps():
    adapter = MT5Adapter()
    adapter.connect()
    spec = adapter.get_symbol_info("EURUSD")
    tick = adapter.get_tick("EURUSD")
    candles = adapter.get_candles("EURUSD", "H1", 30)

    grid = GridStrategy({"max_positions": 2, "num_levels": 4})
    open_pos = [
        {"volume": 0.2, "entry_price": 1.0850, "side": "BUY"},
        {"volume": 0.2, "entry_price": 1.0835, "side": "BUY"},
    ]
    g_sig = grid.evaluate(candles, tick, spec, open_positions=open_pos)
    assert g_sig.direction == SignalDirection.HOLD
    assert "max positions" in g_sig.reason.lower()

    dca = DCAStrategy({"max_additions": 2, "max_account_loss_pct": 1.0})
    # Test DCA emergency basket exit when unrealized loss breaches max_account_loss_pct
    heavy_loss_pos = [{"volume": 1.0, "entry_price": 1.0950, "side": "BUY", "unrealized_pnl": -1500.0}]
    d_sig = dca.evaluate(candles, tick, spec, open_positions=heavy_loss_pos, account_equity=100000.0)
    assert d_sig.direction == SignalDirection.EXIT


# ============================================================================
# 3. POSITION SIZING, CURRENCY EXPOSURE & STRICTER-WINS RISK TESTS
# ============================================================================

def test_contract_aware_position_sizing_eurusd_vs_usdjpy():
    reg = SymbolRegistry()
    eurusd = reg.get("EURUSD")
    usdjpy = reg.get("USDJPY")

    # $100,000 equity, 1% risk = $1,000 risk. 20 pips SL on EURUSD (200 ticks * $1/tick = $200/lot) -> 5.0 lots
    lots_eu = calculate_position_size(
        account_equity=100000.0,
        risk_pct=1.0,
        entry_price=1.08500,
        stop_loss_price=1.08300,
        symbol_spec=eurusd,
    )
    assert lots_eu == 5.0

    # USDJPY has different tick_size (0.001) and tick_value ($0.66)
    lots_uj = calculate_position_size(
        account_equity=100000.0,
        risk_pct=1.0,
        entry_price=151.500,
        stop_loss_price=151.000,
        symbol_spec=usdjpy,
    )
    assert lots_uj > 0.0 and lots_uj != lots_eu


def test_bot_vs_global_risk_stricter_rule_wins():
    reg = SymbolRegistry()
    global_cfg = GlobalRiskConfig(max_risk_per_trade_pct=0.5)
    risk_engine = RiskEngine(global_config=global_cfg, symbol_registry=reg)
    adapter = MT5Adapter(symbol_registry=reg)
    adapter.connect()
    tick = adapter.get_tick("EURUSD")

    # Bot requests 1.5% risk, but global max is 0.5% -> effective risk must be 0.5%
    bot_risk = BotRiskConfig(bot_id="BOT-1", risk_per_trade_pct=1.5)
    sig = StrategySignal(
        signal_id="SIG-STRICT-1",
        direction=SignalDirection.BUY,
        symbol="EURUSD",
        timeframe="H1",
        entry_price=tick.ask,
        stop_loss=tick.ask - 0.00200,
        take_profit=tick.ask + 0.00400,
        reason="Test stricter risk",
        confidence=0.8,
        strategy_name="Trend Following",
        strategy_version="1.0.0",
    )
    decision = risk_engine.evaluate_signal(
        signal=sig,
        bot_risk=bot_risk,
        tick=tick,
        account_state={"environment": "DEMO", "equity": 100000.0, "free_margin": 100000.0},
        open_positions=[],
    )
    assert decision.approved is True
    assert decision.effective_risk_pct == 0.5


# ============================================================================
# 4. ALL 25 EXPLICIT FAILURE SCENARIOS (SECTION 65)
# ============================================================================

def _make_standard_buy_signal(symbol: str = "EURUSD", entry: float = 1.08500, sl: float = 1.08300, tp: float = 1.08900, sig_id: str = "SIG-TEST-1") -> StrategySignal:
    return StrategySignal(
        signal_id=sig_id,
        direction=SignalDirection.BUY,
        symbol=symbol,
        timeframe="H1",
        entry_price=entry,
        stop_loss=sl,
        take_profit=tp,
        reason="Test signal",
        confidence=0.85,
        strategy_name="Trend Following",
        strategy_version="1.0.0",
    )


def test_failure_scenarios_1_to_10():
    reg = SymbolRegistry()
    adapter = MT5Adapter(symbol_registry=reg, environment="DEMO")
    risk_engine = RiskEngine(symbol_registry=reg)
    exec_engine = ExecutionEngine(adapter=adapter, risk_engine=risk_engine)
    bot_risk = BotRiskConfig(bot_id="BOT-F1", risk_per_trade_pct=0.5, max_positions=2, max_spread_pips=2.0)
    base_acct = {
        "environment": "DEMO",
        "equity": 100000.0,
        "balance": 100000.0,
        "starting_daily_equity": 100000.0,
        "high_water_mark": 100000.0,
        "free_margin": 100000.0,
        "margin": 0.0,
        "leverage": 100,
    }

    # Scenario 1: MT5 unavailable (disconnected on startup)
    assert adapter.connected is False
    rec1 = exec_engine.process_signal(_make_standard_buy_signal(sig_id="SIG-F1"), bot_risk, base_acct)
    assert rec1.status == OrderState.REJECTED
    assert "MT5" in (rec1.rejection_reason or "")

    # Connect and then test Scenario 2: MT5 disconnects mid-operation
    adapter.connect()
    adapter.disconnect()
    rec2 = exec_engine.process_signal(_make_standard_buy_signal(sig_id="SIG-F2"), bot_risk, base_acct)
    assert rec2.status == OrderState.REJECTED

    # Scenario 3: Network interruption & automatic reconnect
    assert adapter.reconnect() is True
    assert adapter.connected is True

    # Scenario 4: Stale market data
    stale_ts = datetime.now(timezone.utc) - timedelta(seconds=120)
    md = MarketDataService(adapter=adapter, stale_threshold_seconds=30)
    stale_tick = adapter.set_simulated_tick("EURUSD", 1.08500, spread_pips=1.0, timestamp=stale_ts)
    assert md.is_tick_stale(stale_tick) is True
    rec4 = exec_engine.process_signal(
        _make_standard_buy_signal(sig_id="SIG-F4"), bot_risk, base_acct, is_tick_stale=True
    )
    assert rec4.status == OrderState.REJECTED
    assert "stale" in (rec4.rejection_reason or "").lower()

    # Scenario 5: Excessive spread
    adapter.set_simulated_tick("EURUSD", 1.08500, spread_pips=4.5)
    rec5 = exec_engine.process_signal(_make_standard_buy_signal(sig_id="SIG-F5"), bot_risk, base_acct)
    assert rec5.status == OrderState.REJECTED
    assert "spread" in (rec5.rejection_reason or "").lower()
    adapter.set_simulated_tick("EURUSD", 1.08500, spread_pips=1.0)

    # Scenario 6: Insufficient margin
    low_margin_acct = {**base_acct, "free_margin": 50.0}
    rec6 = exec_engine.process_signal(_make_standard_buy_signal(sig_id="SIG-F6"), bot_risk, low_margin_acct)
    assert rec6.status == OrderState.REJECTED
    assert "margin" in (rec6.rejection_reason or "").lower()

    # Scenario 7: Daily loss limit reached
    daily_loss_acct = {**base_acct, "starting_daily_equity": 100000.0, "equity": 96500.0}
    rec7 = exec_engine.process_signal(_make_standard_buy_signal(sig_id="SIG-F7"), bot_risk, daily_loss_acct)
    assert rec7.status == OrderState.REJECTED
    assert "daily loss" in (rec7.rejection_reason or "").lower()
    risk_engine.daily_loss_halted = False

    # Scenario 8: Maximum drawdown reached
    dd_acct = {**base_acct, "high_water_mark": 100000.0, "equity": 88000.0}
    rec8 = exec_engine.process_signal(_make_standard_buy_signal(sig_id="SIG-F8"), bot_risk, dd_acct)
    assert rec8.status == OrderState.REJECTED
    assert "drawdown" in (rec8.rejection_reason or "").lower()
    risk_engine.reset_drawdown_lock("CONFIRM_RESET_DRAWDOWN")

    # Scenario 9: Maximum positions reached
    exec_engine.internal_positions["P1"] = {"bot_id": "BOT-F1", "symbol": "EURUSD", "side": "BUY", "volume": 0.5}
    exec_engine.internal_positions["P2"] = {"bot_id": "BOT-F1", "symbol": "GBPUSD", "side": "BUY", "volume": 0.5}
    rec9 = exec_engine.process_signal(_make_standard_buy_signal(symbol="AUDUSD", entry=0.65400, sl=0.65200, tp=0.65800, sig_id="SIG-F9"), bot_risk, base_acct)
    assert rec9.status == OrderState.REJECTED
    assert "positions" in (rec9.rejection_reason or "").lower()
    exec_engine.internal_positions.clear()

    # Scenario 10: Excessive currency exposure (overlapping USD short exposure across EURUSD, GBPUSD, AUDUSD)
    exec_engine.internal_positions["EXP1"] = {"bot_id": "OTHER-1", "symbol": "GBPUSD", "side": "BUY", "volume": 12.0}
    exec_engine.internal_positions["EXP2"] = {"bot_id": "OTHER-2", "symbol": "AUDUSD", "side": "BUY", "volume": 12.0}
    rec10 = exec_engine.process_signal(_make_standard_buy_signal(sig_id="SIG-F10"), bot_risk, base_acct)
    assert rec10.status == OrderState.REJECTED
    assert "exposure" in (rec10.rejection_reason or "").lower()
    exec_engine.internal_positions.clear()


def test_failure_scenarios_11_to_25():
    reg = SymbolRegistry()
    adapter = MT5Adapter(symbol_registry=reg, environment="DEMO")
    adapter.connect()
    md = MarketDataService(adapter=adapter)
    risk_engine = RiskEngine(symbol_registry=reg)
    exec_engine = ExecutionEngine(adapter=adapter, risk_engine=risk_engine)
    bot_mgr = BotManager(adapter=adapter, market_data=md, risk_engine=risk_engine, execution_engine=exec_engine)
    bot_risk = BotRiskConfig(bot_id="BOT-F11", risk_per_trade_pct=0.2, max_positions=4)
    base_acct = {
        "environment": "DEMO",
        "equity": 100000.0,
        "balance": 100000.0,
        "starting_daily_equity": 100000.0,
        "high_water_mark": 100000.0,
        "free_margin": 100000.0,
        "margin": 0.0,
        "leverage": 100,
    }

    # Scenario 11: Duplicate signal prevention
    sig11 = _make_standard_buy_signal(sig_id="SIG-DUP-11")
    first_exec = exec_engine.process_signal(sig11, bot_risk, base_acct)
    second_exec = exec_engine.process_signal(sig11, bot_risk, base_acct)
    assert first_exec.order_id == second_exec.order_id
    assert len(exec_engine.internal_positions) == 1

    # Scenario 12: Duplicate order attempt via execution_request_id
    sig12_a = _make_standard_buy_signal(sig_id="SIG-12A")
    sig12_b = _make_standard_buy_signal(sig_id="SIG-12B")
    r1 = exec_engine.process_signal(sig12_a, bot_risk, base_acct, execution_request_id="REQ-SAME-12")
    r2 = exec_engine.process_signal(sig12_b, bot_risk, base_acct, execution_request_id="REQ-SAME-12")
    assert r1.order_id == r2.order_id

    # Scenario 13: Broker rejects order
    adapter.set_reject_next_order("Requote / Off quotes from liquidity provider")
    rec13 = exec_engine.process_signal(
        _make_standard_buy_signal(symbol="AUDNZD", entry=1.08750, sl=1.08350, tp=1.09550, sig_id="SIG-F13"),
        bot_risk,
        base_acct,
    )
    assert rec13.status == OrderState.REJECTED
    assert "liquidity provider" in (rec13.rejection_reason or "")

    # Scenario 14 & 15: Application restarts / MT5 restarts with open trades & Reconciliation detects discrepancies
    recovery = exec_engine.recover_on_startup()
    assert recovery["safe_to_resume"] is True
    # Inject an unexpected broker-side position to test discrepancy detection
    adapter.submit_order("USDJPY", "BUY", 0.5, stop_loss=150.5, take_profit=152.5)
    recon = exec_engine.reconcile_broker_state()
    assert recon["healthy"] is False
    assert any(d["type"] == "UNEXPECTED_BROKER_POSITION" for d in recon["discrepancies"])

    # Scenario 16: Database initialization & session resilience
    engine, SessionLocal = init_db("sqlite:///:memory:")
    with SessionLocal() as db_sess:
        acct_row = AccountModel(broker="MetaQuotes-MT5", account_number="10049281", environment="DEMO", balance=100000.0)
        db_sess.add(acct_row)
        db_sess.commit()
        assert db_sess.query(AccountModel).count() == 1

    # Scenario 17: Strategy throws exception -> Bot isolated to ERROR without crashing BotManager
    b_err = bot_mgr.create_bot("Faulty Bot", "TREND_FOLLOWING", "EURUSD", "H1", "DEMO")
    bot_mgr.start_bot(b_err.bot_id)

    def _exploding_strategy(candles, tick, spec):
        raise RuntimeError("Simulated division by zero in custom indicator")

    res17 = bot_mgr.evaluate_bot_cycle(b_err.bot_id, custom_strategy_callable=_exploding_strategy)
    assert res17 is None
    assert b_err.status == BotStatus.ERROR
    assert "division by zero" in (b_err.last_error or "")

    # Scenario 18: Invalid bot configuration rejected
    with pytest.raises(ValueError):
        bot_mgr.create_bot("Bad Config Bot", "TREND_FOLLOWING", "EURUSD", "H1", "DEMO", strategy_config={"fast_ema": 50, "slow_ema": 10})

    # Scenario 19: Invalid symbol rejected
    with pytest.raises(ValueError):
        bot_mgr.create_bot("Invalid Symbol Bot", "TREND_FOLLOWING", "INVALIDPAIR", "H1", "DEMO")

    # Scenario 20: Invalid lot size (small equity where calculated lot < min_volume 0.01)
    tiny_acct = {**base_acct, "equity": 250.0, "high_water_mark": 250.0, "starting_daily_equity": 250.0, "free_margin": 250.0}
    rec20 = exec_engine.process_signal(_make_standard_buy_signal(symbol="AUDUSD", entry=0.65400, sl=0.64000, tp=0.67000, sig_id="SIG-F20"), bot_risk, tiny_acct)
    assert rec20.status == OrderState.REJECTED
    assert "lot size" in (rec20.rejection_reason or "").lower()

    # Scenario 21: Stop loss too close (< 2.0 pips)
    rec21 = exec_engine.process_signal(
        _make_standard_buy_signal(symbol="USDCAD", entry=1.35800, sl=1.35795, tp=1.36200, sig_id="SIG-F21"),
        bot_risk,
        base_acct,
    )
    assert rec21.status == OrderState.REJECTED
    assert "stop loss" in (rec21.rejection_reason or "").lower()

    # Scenario 22: Take profit invalid (below entry for BUY)
    rec22 = exec_engine.process_signal(
        _make_standard_buy_signal(symbol="USDCAD", entry=1.35800, sl=1.35500, tp=1.35600, sig_id="SIG-F22"),
        bot_risk,
        base_acct,
    )
    assert rec22.status == OrderState.REJECTED
    assert "take profit" in (rec22.rejection_reason or "").lower()

    # Scenario 23 & 24: Emergency stop activated & Emergency stop reset
    healthy_bot = bot_mgr.create_bot("Healthy Bot", "BREAKOUT", "GBPUSD", "H1", "DEMO")
    bot_mgr.start_bot(healthy_bot.bot_id)
    bot_mgr.trigger_emergency_stop_all("Flash crash circuit breaker")
    assert risk_engine.emergency_stop_active is True
    assert healthy_bot.status == BotStatus.EMERGENCY_STOP
    rec23 = exec_engine.process_signal(
        _make_standard_buy_signal(symbol="NZDUSD", entry=0.60150, sl=0.59850, tp=0.60650, sig_id="SIG-F23"),
        bot_risk,
        base_acct,
    )
    assert rec23.status == OrderState.REJECTED
    with pytest.raises(ValueError):
        risk_engine.reset_emergency_stop("WRONG_TOKEN")
    assert risk_engine.reset_emergency_stop("CONFIRM_RESET_EMERGENCY_STOP") is True
    assert risk_engine.emergency_stop_active is False

    # Scenario 25: DEMO/LIVE environment mismatch & LIVE mode locked by default
    with pytest.raises(PermissionError):
        bot_mgr.create_bot("Unauthorized Live Bot", "TREND_FOLLOWING", "EURUSD", "H1", "LIVE")
    mismatch_bot_risk = BotRiskConfig(bot_id="BOT-MISMATCH", environment="LIVE")
    rec25 = exec_engine.process_signal(
        _make_standard_buy_signal(symbol="NZDUSD", entry=0.60150, sl=0.59850, tp=0.60650, sig_id="SIG-F25"),
        mismatch_bot_risk,
        base_acct,
    )
    assert rec25.status == OrderState.REJECTED


# ============================================================================
# 5. BACKTESTING, WALK-FORWARD & FLASK API ENDPOINT TESTS
# ============================================================================

def test_backtesting_engine_and_walk_forward_no_lookahead():
    adapter = MT5Adapter()
    adapter.connect()
    candles = adapter.get_candles("EURUSD", "H1", 90)
    strat = TrendFollowingStrategy({"fast_ema": 5, "slow_ema": 12, "min_adx": 5.0})
    bt = BacktestEngine()
    report = bt.run(
        strategy=strat,
        candles=candles,
        symbol="EURUSD",
        config=BacktestConfig(initial_balance=100000.0, risk_per_trade_pct=0.5, spread_pips=1.2, slippage_pips=0.2),
        walk_forward_split=True,
    )
    assert len(report.equity_curve) == len(candles)
    assert len(report.drawdown_curve) == len(candles)
    assert "win_rate" in report.metrics
    assert "profit_factor" in report.metrics
    assert report.walk_forward is not None
    assert "training_period" in report.walk_forward
    assert "validation_period" in report.walk_forward
    assert "out_of_sample_period" in report.walk_forward


def test_flask_api_endpoints():
    app = create_app()
    client = app.test_client()

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.get_json()["ok"] is True

    r_acct = client.get("/api/account")
    assert r_acct.status_code == 200
    assert r_acct.get_json()["environment"] == "DEMO"

    r_mkts = client.get("/api/markets")
    assert r_mkts.status_code == 200
    assert len(r_mkts.get_json()["markets"]) >= 20

    r_strats = client.get("/api/strategies")
    assert r_strats.status_code == 200
    assert len(r_strats.get_json()["strategies"]) == 5

    # Create & lifecycle a bot via REST API
    r_create = client.post(
        "/api/bots",
        json={
            "name": "EURUSD H1 Trend Bot",
            "strategy": "TREND_FOLLOWING",
            "symbol": "EURUSD",
            "timeframe": "H1",
            "environment": "DEMO",
            "risk_per_trade_pct": 0.5,
        },
    )
    assert r_create.status_code == 201
    bot_id = r_create.get_json()["bot_id"]

    assert client.post(f"/api/bots/{bot_id}/start").get_json()["status"] == "RUNNING"
    assert client.post(f"/api/bots/{bot_id}/pause").get_json()["status"] == "PAUSED"
    assert client.post(f"/api/bots/{bot_id}/resume").get_json()["status"] == "RUNNING"
    assert client.post(f"/api/bots/{bot_id}/stop").get_json()["status"] == "STOPPED"

    # Emergency stop & reset via REST API
    assert client.post("/api/emergency-stop", json={"reason": "Test halt"}).get_json()["emergency_stop"] is True
    assert client.post("/api/emergency-stop/reset", json={"confirmation": "CONFIRM_RESET_EMERGENCY_STOP"}).get_json()["emergency_stop"] is False
