"""Safety and causal entry tests for the replacement strategy."""
import math
from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from config import Config, ConfigError
from market_data import Candle, CandleSeries
from risk_manager import RiskManager
from storage import Storage
from strategy import Signal, strategy_for_market
from trade_executor import TradeExecutor


def config(**changes):
    values = dict(app_id="test", api_token="test", deriv_strategy_mode="selective_pullback",
                  stake=1.0, currency="USD", duration=3, duration_unit="m",
                  max_open_contracts=1, max_consecutive_losses=3,
                  daily_loss_limit=5.0, loss_cooldown_minutes=0,
                  ai_brain_enabled=False, openai_advisor_enabled=False)
    values.update(changes)
    return Config(**values)


def market(sign=1):
    now = 1800000000
    result = {}
    for key, gran in (("1m", 60), ("5m", 300), ("1h", 3600)):
        bars = []
        for i in range(260):
            price = 100 + i * .06 + .08 * math.sin(i / 3)
            bars.append(Candle(now - (260-i)*gran, price-.02, price+.2, price-.2, price))
        if key == "1m":
            from indicators import ema
            level = ema([b.close for b in bars[:-2]], 20)[-1]
            bars[-2] = Candle(now-120, level+.12, level+.15, level-.12, level-.04)
            bars[-1] = Candle(now-60, level-.03, level+.25, level-.08, level+.22)
        if sign == -1:
            bars = [Candle(b.epoch, 300-b.open, 300-b.low, 300-b.high, 300-b.close)
                    for b in bars]
        result[key] = CandleSeries("R_10", gran, bars)
    return result, now


@pytest.mark.parametrize("sign,direction", [(1, "CALL"), (-1, "PUT")])
def test_confirmed_pullback_in_aligned_trend(sign, direction):
    series, now = market(sign)
    sig = strategy_for_market("R_10", config()).evaluate("R_10", series, now=now)
    assert sig.direction == direction, sig.reasons
    assert sig.strategy_id == "selective_pullback_v1"
    assert sig.selected_duration == 3


@pytest.mark.parametrize("frame", ["5m", "1h"])
def test_higher_timeframe_disagreement_blocks(frame):
    series, now = market()
    series[frame] = market(-1)[0][frame]
    sig = strategy_for_market("R_10", config()).evaluate("R_10", series, now=now)
    assert not sig.actionable
    assert "alignment" in " ".join(sig.reasons)


@pytest.mark.parametrize("kind", ["flat", "extended", "unconfirmed", "stale", "gap", "nan", "short"])
def test_bad_setups_are_rejected(kind):
    series, now = market()
    bars = series["1m"].candles
    b = bars[-1]
    if kind == "flat":
        for s in series.values():
            s.candles = [Candle(c.epoch, 100, 100.1, 99.9, 100) for c in s.candles]
    elif kind == "extended":
        bars[-1] = Candle(b.epoch, b.open, b.high+5, b.low, b.close+5)
    elif kind == "unconfirmed":
        bars[-1] = Candle(b.epoch, b.close, b.high, b.low, b.open)
    elif kind == "stale":
        now += 180
    elif kind == "gap":
        del bars[-4]
    elif kind == "nan":
        bars[-1] = replace(b, close=float("nan"))
    elif kind == "short":
        series["1h"].candles = series["1h"].candles[-20:]
    assert not strategy_for_market("R_10", config()).evaluate("R_10", series, now=now).actionable


def test_forming_bar_does_not_change_signal():
    series, now = market()
    strategy = strategy_for_market("R_10", config())
    before = strategy.evaluate("R_10", series, now=now)
    for s in series.values():
        s.candles.append(Candle(now, 1, 9999, 0, 9999))
    after = strategy.evaluate("R_10", series, now=now)
    assert (before.direction, before.candle_epoch, before.reasons) == (after.direction, after.candle_epoch, after.reasons)


def test_nearby_resistance_blocks(monkeypatch):
    series, now = market()
    price = series["1m"].candles[-1].close
    monkeypatch.setattr("strategy.find_swing_levels", lambda *a, **k: ([], [price+.05]))
    sig = strategy_for_market("R_10", config()).evaluate("R_10", series, now=now)
    assert not sig.actionable
    assert "opposing" in " ".join(sig.reasons)


@pytest.mark.parametrize("symbol", ["BOOM600", "CRASH900"])
def test_boom_crash_never_routes_to_multiplier(symbol):
    series, now = market()
    sig = strategy_for_market(symbol, config()).evaluate(symbol, series, now=now)
    assert not sig.actionable
    assert sig.contract_type is None


@pytest.mark.parametrize("override", [dict(account_mode="real"), dict(stake=2),
    dict(martingale_enabled=True), dict(max_open_contracts=2), dict(max_consecutive_losses=0),
    dict(daily_loss_limit=10), dict(ai_brain_enabled=True), dict(duration=1)])
def test_replacement_rejects_unsafe_configuration(override):
    with pytest.raises(ConfigError):
        config(**override)


def test_observation_mode_cannot_reach_broker(tmp_path):
    cfg = config()
    store = Storage(str(tmp_path / "test.db"), "", "UTC")
    try:
        client = MagicMock()
        risk = RiskManager(cfg, store)
        assert risk.can_trade().code == "observation_only"
        executor = TradeExecutor(client, cfg, risk, store)
        for symbol, contract in (("R_10", None), ("BOOM600", "MULTDOWN")):
            sig = Signal(symbol, None, "CALL", 100, contract_type=contract)
            assert not executor.execute(sig, symbol).ok
        assert not client.mock_calls
    finally:
        store.close()


@pytest.mark.parametrize("web", [False, True])
@pytest.mark.parametrize("automatic", [False, True])
def test_scanner_observes_despite_risk_block_and_never_executes(tmp_path, monkeypatch, web, automatic):
    from threading import Event
    from bot import TradingBot
    from webapp import bot_service
    from webapp.state import BotState
    series, now = market()
    monkeypatch.setattr("time.time", lambda: now)
    state = BotState()
    monkeypatch.setattr(bot_service, "STATE", state)
    cfg = config(db_path=str(tmp_path / "scan.db"), csv_path="", selective_auto_unlock=automatic)
    bot = bot_service.WebBot(cfg, Event()) if web else TradingBot(cfg)
    try:
        bot._connection_ready = MagicMock(return_value=True)
        bot._monitor_open_contracts = MagicMock()
        bot._publish_connection = MagicMock()
        bot.client = MagicMock(connected=True, connection_generation=1)
        bot.market = MagicMock()
        bot.market.next_scan_batch.return_value = {10: "R_10"}
        bot.market.fetch_multi_timeframe.return_value = series
        bot.market.warmup_ok.return_value = True
        bot.executor = MagicMock()
        bot.scan_once()
        assert bot.storage._conn.execute(
            "SELECT COUNT(*) FROM shadow_signals WHERE strategy_id='selective_pullback_v1'"
        ).fetchone()[0] == 1
        bot.executor.execute.assert_not_called()
        if automatic:
            assert bot.storage._conn.execute('SELECT COUNT(*) FROM unlock_samples WHERE source=\'live\'').fetchone()[0] == 1
            assert not bot.risk.validation.summary()['unlocked_markets']
        if web:
            assert state.brain["observation_only"] is True
    finally:
        bot.ai_brain.focus.close()
        bot.storage.close()


def test_loss_limits_remain_effective_after_restart(tmp_path):
    cfg = config(db_path=str(tmp_path / "risk.db"))
    store = Storage(cfg.db_path, "", "UTC")
    risk = RiskManager(cfg, store)
    for _ in range(3):
        risk.record_result(-1)
    store.close()
    store = Storage(cfg.db_path, "", "UTC")
    try:
        risk = RiskManager(cfg, store)
        assert not risk.check_consecutive_losses().allowed
        assert not risk.check_pause().allowed
        store.add_realised_pnl(-2)
        assert not risk.check_daily_loss(1).allowed
        assert risk.next_stake("R_10") == 1
    finally:
        store.close()
