"""Regression checks using isolated SQLite stores and mocked broker responses."""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ai_brain import AIBrain
from config import Config
from deriv_client import DerivClient, DerivError
from storage import Storage, TradeRecord
from strategy import Signal, Strategy
from webapp import bot_service
from webapp.state import BotState


@pytest.fixture
def store(tmp_path):
    db = Storage(str(tmp_path / 'brain.db'), '')
    yield db
    db.close()


def add_results(store, wins, losses, family='trend_confluence_v1', start=1):
    for i in range(wins + losses):
        win = i < wins
        store.insert_trade(TradeRecord(
            contract_id=start + i, symbol='R_100', index_value=100,
            direction='CALL', stake=1, base_stake=1, duration=1,
            duration_unit='m', status='won' if win else 'lost',
            profit=0.8 if win else -1, resolved=1, strategy_id=family,
        ))


def brain(store):
    return AIBrain(Config(app_id='test', api_token='test', ai_brain_enabled=True), store)


@pytest.mark.parametrize('wins,losses,frozen', [(79,21,False), (80,20,True),
                                             (99,0,False), (80,21,False)])
def test_threshold_all_settled_minimum_100(store, wins, losses, frozen):
    add_results(store, wins, losses)
    b = brain(store)
    _, _, report = b.select_strategy()
    assert report['learning']['frozen'] is frozen
    assert report['learning']['trades'] == wins + losses


def test_excludes_unsettled_cancelled_and_other_families(store):
    add_results(store, 79, 20)
    add_results(store, 20, 0, family='other', start=200)
    for cid, status, resolved in [(300,'pending',0), (301,'unresolved',0),
                                  (302,'cancelled',1)]:
        store.insert_trade(TradeRecord(
            contract_id=cid, symbol='R_100', index_value=100, direction='CALL',
            stake=1, duration=1, duration_unit='m', status=status,
            profit=1, resolved=resolved))
    assert brain(store).select_strategy()[2]['learning']['frozen'] is False
    assert store.learning_progress('trend_confluence_v1')['trades'] == 99


def test_all_history_not_only_recent_100(store):
    add_results(store, 0, 100)
    add_results(store, 80, 20, start=200)
    report = brain(store).select_strategy()[2]
    assert report['learning']['win_rate'] == 40
    assert report['learning']['frozen'] is False


def test_freeze_survives_restart_and_new_results(store):
    add_results(store, 80, 20)
    store.save_brain_duration_choice('trend_confluence_v1','R_100',
                                   {'duration': 3, 'duration_unit':'m'})
    b = brain(store)
    policy, strategy, report = b.select_strategy()
    before = b.rank([Signal('R_100',100,'CALL',85)])[0].ai_score
    parameters = (strategy.cfg.min_signal_score, strategy.cfg.rsi_min)
    add_results(store, 0, 150, start=1000)
    path = store.db_path
    # Independent store connection simulates process restart.
    reopened = Storage(path, '')
    try:
        restarted = brain(reopened)
        restarted.cfg = replace(restarted.cfg, min_signal_score=90, duration=5)
        restarted._selection_counter = 39
        restarted._generate_profile = Mock(side_effect=AssertionError('must not mutate'))
        restarted._schedule_duration_research = Mock(side_effect=AssertionError('must not research'))
        policy2, strategy2, report2 = restarted.select_strategy()
        assert policy2 == policy
        assert (strategy2.cfg.min_signal_score, strategy2.cfg.rsi_min) == parameters
        assert report2['learning']['frozen'] is True
        assert report2['learning']['win_rate'] < 80
        assert restarted.rank([Signal('R_100',100,'CALL',85)])[0].ai_score == before
        assert restarted.select_duration('R_100', {}, strategy2, policy)['duration'] == 3
        assert restarted.select_duration('NEW', {}, strategy2, policy)['duration'] == 1
        assert reopened.learning_freeze('other') is None
    finally:
        reopened.close()


def test_frozen_duration_worker_discards_pending_jobs(store):
    add_results(store,80,20)
    b = brain(store)
    _, strategy, _ = b.select_strategy()
    key = ('R_100','trend_confluence_v1','baseline')
    b._duration_queue.append((key, 1, [], [], [], strategy))
    b._duration_queued.add(key)
    store.save_duration_study = Mock(side_effect=AssertionError('frozen study write'))
    b._duration_worker()
    store.save_duration_study.assert_not_called()


def test_settlement_triggers_freeze_without_another_strategy_selection(store):
    from bot import TradingBot
    add_results(store, 79, 20)
    store.insert_trade(TradeRecord(contract_id=100, symbol='R_100', index_value=100,
        direction='CALL', stake=1, duration=1, duration_unit='m'))
    b = brain(store)
    bot = object.__new__(TradingBot)
    bot.cfg, bot.storage, bot.ai_brain = b.cfg, store, b
    def settle(cid):
        store.update_trade_result(cid, status='won', profit=0.8, resolved=True)
        return {'resolved': True, 'status': 'won', 'profit': 0.8}
    bot.monitor = SimpleNamespace(poll_result=settle)
    bot._monitor_open_contracts()
    assert store.learning_freeze('trend_confluence_v1') is not None


def test_mixed_scan_uses_each_strategy_evidence(store):
    add_results(store, 80, 20)
    add_results(store, 0, 25, family='other', start=200)
    b = brain(store)
    b.select_strategy()
    b._ranking_evidence = Mock(wraps=b._ranking_evidence)
    signals = [Signal('R_100', 100, 'CALL', 85),
               Signal('R_100', 100, 'CALL', 85, strategy_id='other')]
    assert len(b.rank(signals)) == 2
    assert {call.args[0] for call in b._ranking_evidence.call_args_list} == {
        'trend_confluence_v1', 'other'}


@pytest.fixture
def webbot(monkeypatch):
    state = BotState()
    monkeypatch.setattr(bot_service, 'STATE', state)
    bot = object.__new__(bot_service.WebBot)
    bot._last_balance_attempt = 0
    bot.client = SimpleNamespace(account_id='demo', account_type='demo', currency='USD',
                                 balance_now=Mock(return_value=100))
    return bot, state


def test_balance_reflects_wins_losses_and_preserves_last_good_on_failure(webbot):
    bot, state = webbot
    for balance in [100, 105, 103]:
        bot.client.balance_now.return_value = balance
        bot._refresh_account(force=True)
        assert state.account['balance'] == balance
        assert state.account['balance_updated_at']
        assert state.account['balance_error'] is None
    bot.client.balance_now.side_effect = DerivError('offline')
    bot._refresh_account(force=True)
    assert state.account['balance'] == 103
    assert state.account['balance_error']


def test_periodic_balance_refresh_throttled_but_settlement_forces_it(webbot, monkeypatch):
    bot, state = webbot
    clock = Mock(return_value=100)
    monkeypatch.setattr(bot_service.time, 'monotonic', clock)
    bot._refresh_account()
    bot._refresh_account()
    assert bot.client.balance_now.call_count == 1
    clock.return_value = 131
    bot._refresh_account()
    assert bot.client.balance_now.call_count == 2
    bot.storage = Mock()
    bot.storage.count_open_trades.side_effect = [1, 0]
    bot.risk = Mock()
    bot.risk.status.return_value = {}
    bot._refresh_trades = Mock()
    bot._publish_open_contracts = Mock()
    monkeypatch.setattr(bot_service.TradingBot, '_monitor_open_contracts', lambda self: None)
    bot._monitor_open_contracts()
    assert bot.client.balance_now.call_count == 3
    bot._refresh_trades.assert_called_once()


def test_missing_broker_balance_does_not_silently_reuse_cached_balance():
    client = DerivClient(Config(app_id='test',api_token='test'))
    client.balance = 100
    client._send = Mock(return_value={'balance': {}})
    with pytest.raises(DerivError):
        client.balance_now()
