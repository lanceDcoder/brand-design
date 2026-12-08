from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
import time

import pytest

from ai_brain import AIBrain
from config import Config
from focused_evolution import (FocusedEvolution, assumptions, forward_passes,
                               mutate, promising_parent, shortlist)
from market_data import Candle
from storage import Storage, TradeRecord
from strategy import Signal


FAMILY = 'trend_confluence_v1'


@pytest.fixture
def setup(tmp_path):
    cfg = Config(app_id='test', api_token='test', db_path=str(tmp_path/'focus.db'))
    store = Storage(cfg.db_path, '')
    store.save_profile_selection(FAMILY, 'focused')
    yield cfg, store, FocusedEvolution(cfg, store)
    store.close()


def trades(store, symbol, wins, losses, start=1, profile='baseline'):
    for i in range(wins+losses):
        win = i < wins
        store.insert_trade(TradeRecord(contract_id=start+i, symbol=symbol,
            index_value=10, direction='CALL', stake=1, base_stake=1, duration=1,
            duration_unit='m', strategy_id=FAMILY, strategy_variant=profile,
            resolved=1, status='won' if win else 'lost', profit=.8 if win else -1))


def test_shortlist_rejects_tiny_samples_and_prefers_positive_returns(setup):
    _, store, _ = setup
    trades(store, 'TINY', 2, 0)
    trades(store, 'GOOD', 7, 3, 100)
    trades(store, 'BAD', 2, 9, 200)
    assert [r['symbol'] for r in shortlist(store, FAMILY)] == ['GOOD']
    assert promising_parent(store, FAMILY) == 'baseline'


def test_focus_holds_without_approval_and_does_not_explore_live(setup):
    cfg, store, _ = setup
    b = AIBrain(cfg, store)
    b._selection_counter = 39
    b._generate_profile = Mock(side_effect=AssertionError('legacy exploration must stay off'))
    assert b.select_strategy()[2]['phase'] == 'focused evolution'
    assert b.rank([Signal('R_10', 10, 'CALL', 99)]) == []


def test_forward_requires_profit_improvement_confidence_and_samples():
    parent = dict(trades=30, wins=18, win_rate=60, net_profit=1, drawdown=2)
    child = dict(trades=30, wins=25, win_rate=83.33, net_profit=13.75, drawdown=2)
    assert forward_passes(child, parent, 1.75, 1)
    for changes in [{'trades': 5}, {'net_profit': -1}, {'win_rate': 60},
                    {'wins': 18}, {'drawdown': 100}]:
        assert not forward_passes({**child, **changes}, parent, 1.75, 1)


def test_mutation_never_changes_stake_or_risk():
    params = dict(min_signal_score=60, rsi_min=50., rsi_max=70.)
    for i in range(60):
        child = mutate(params, i)
        assert set(child) == set(params)
        assert sum(child[k] != params[k] for k in params) == 1
        assert child['rsi_max'] - child['rsi_min'] >= 8


def candle_data(end=1000):
    return {'1m': [Candle(i*60, 1, 2, 0, 1.5) for i in range(1, end+1)],
            '5m': [], '1h': []}


def test_historical_success_only_stages_trial_then_uses_later_candles(setup, monkeypatch):
    cfg, store, focus = setup
    trades(store, 'GOOD', 7, 3)
    parent = dict(train_trades=40, train_net_profit=2, validation_trades=30,
                  validation_net_profit=1, validation_win_rate=60)
    child = {**parent, 'validation_win_rate': 80, 'validation_net_profit': 12}
    tester = Mock()
    tester.return_value.run_duration_study.side_effect = [{1: parent}, {1: child}]
    monkeypatch.setattr('focused_evolution.Backtester', tester)
    selection = store.profile_selections()[FAMILY]
    focus._review(store, FAMILY, 'GOOD', 'CALL', 'baseline', cfg, candle_data(), selection)
    state = store.focus_states(FAMILY)['GOOD']
    assert state['stage'] == 'awaiting_forward'
    assert state['trial']['after_epoch'] == 60000
    assert not focus.approval(FAMILY, 'GOOD')
    assert store.adaptive_strategy_profiles(FAMILY) == []
    tester.return_value.run.side_effect = [
        SimpleNamespace(n=30, wins=18, win_rate=60, net_profit=1., max_drawdown=2.),
        SimpleNamespace(n=30, wins=25, win_rate=83.33, net_profit=13.75, max_drawdown=2.)]
    focus._review(store, FAMILY, 'GOOD', 'CALL', 'baseline', cfg, candle_data(1200), selection)
    for call in tester.return_value.run.call_args_list:
        assert call.kwargs['start_index'] == 1000
    state = store.focus_states(FAMILY)['GOOD']
    assert state['stage'] == 'promoted'
    assert state['approved']['profile'] == 'evolved_001'
    assert focus.approval(FAMILY, 'GOOD')
    restarted = AIBrain(cfg, store)
    assert restarted.select_strategy(symbol='GOOD')[0] == 'evolved_001'
    signal = Signal('GOOD', 10, 'CALL', 80, strategy_variant='evolved_001')
    assert focus.allows(signal)
    assert not focus.allows(replace(signal, direction='PUT'))
    assert not focus.allows(replace(signal, strategy_variant='baseline'))
    trades(store, 'GOOD', 0, 8, 100, 'evolved_001')
    assert not focus.approval(FAMILY, 'GOOD')


@pytest.mark.parametrize('freeze,change_mode', [(True, False), (False, True)])
def test_pending_work_cannot_promote_after_freeze_or_mode_change(setup, freeze, change_mode, monkeypatch):
    cfg, store, focus = setup
    selection = store.profile_selections()[FAMILY]
    if freeze:
        store.save_learning_freeze(FAMILY, {'profile': 'baseline'})
    if change_mode:
        store.save_profile_selection(FAMILY, 'baseline')
    tester = Mock(side_effect=AssertionError('must not research'))
    monkeypatch.setattr('focused_evolution.Backtester', tester)
    focus._review(store, FAMILY, 'R_10', 'CALL', 'baseline', cfg, candle_data(), selection)
    assert store.focus_states(FAMILY) == {}


def test_expired_or_changed_assumptions_cannot_trade(setup):
    cfg, store, focus = setup
    trades(store, 'GOOD', 8, 2)
    approval = dict(profile='baseline', direction='CALL', duration=1,
                    approved_at=time.time()-90000, trade_id_at_promotion=10,
                    assumptions=assumptions(cfg))
    store.save_focus_state(FAMILY, 'GOOD', {'approved': approval})
    assert not focus.approval(FAMILY, 'GOOD')
    approval['approved_at'] = time.time()
    approval['assumptions']['require_htf_confirmation'] = False
    store.save_focus_state(FAMILY, 'GOOD', {'approved': approval})
    assert not focus.approval(FAMILY, 'GOOD')


def test_boom_crash_not_promoted_by_fixed_expiry_model(setup):
    cfg, store, focus = setup
    family = 'boom_crash_spike_fade_v1'
    store.save_profile_selection(family, 'focused')
    assert 'unavailable' in focus.summary(family)['note']
    assert not focus.allows(Signal('BOOM600', 0, 'PUT', 99,
                                 contract_type='MULTDOWN', strategy_id=family))
