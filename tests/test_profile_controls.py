from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import Mock
from types import SimpleNamespace

import pytest

from ai_brain import AIBrain
from config import Config
from storage import Storage, TradeRecord
from strategy import BoomCrashStrategy
from webapp import profile_controls


@pytest.fixture
def store(tmp_path):
    db = Storage(str(tmp_path / 'profiles.db'), '')
    yield db
    db.close()


@pytest.fixture
def cfg():
    return Config(app_id='test', api_token='test', ai_brain_enabled=True)


def generated(store, family='trend_confluence_v1', name='evolved_001'):
    store.save_adaptive_strategy_profile(family, name,
        {'min_signal_score': 72, 'rsi_min': 45, 'rsi_max': 65}, 'baseline', 1)


def test_manual_selection_survives_restart_and_auto_restores_selection(store, cfg):
    generated(store)
    profile_controls.choose_profile(cfg, store, 'trend_confluence_v1', 'evolved_001')
    with _reopen(store) as reopened:
        brain = AIBrain(cfg, reopened)
        brain._generate_profile = Mock(side_effect=AssertionError('manual must not generate'))
        brain._selection_counter = 39
        name, strategy, report = brain.select_strategy()
        assert name == 'evolved_001'
        assert strategy.cfg.min_signal_score == 72
        assert report['phase'] == 'manual selection'
        assert brain.select_strategy(BoomCrashStrategy)[0] != 'evolved_001'
        profile_controls.choose_profile(cfg, store, 'trend_confluence_v1', 'auto')
        assert brain.select_strategy()[2]['phase'] != 'manual selection'


@contextmanager
def _reopen(store):
    db = Storage(store.db_path, '')
    try:
        yield db
    finally:
        db.close()


@pytest.mark.parametrize('family,profile', [
    ('unknown', 'baseline'), ('trend_confluence_v1', 'missing'),
    ('boom_crash_spike_fade_v1', 'evolved_001'),
    ('trend_confluence_v1', []), ([], 'baseline')])
def test_rejects_invalid_and_cross_family_choices(store, cfg, family, profile):
    generated(store)
    with pytest.raises(ValueError):
        profile_controls.choose_profile(cfg, store, family, profile)
    assert store.profile_selections() == {}


def test_catalogue_keeps_families_and_settled_results_separate(store, cfg):
    generated(store)
    generated(store, 'boom_crash_spike_fade_v1')
    for cid, family, profit, resolved, status in [
        (1, 'trend_confluence_v1', 0.8, 1, 'won'),
        (2, 'trend_confluence_v1', -1, 1, 'lost'),
        (3, 'trend_confluence_v1', 0, 1, 'sold'),
        (4, 'trend_confluence_v1', 10, 0, 'pending'),
        (5, 'trend_confluence_v1', 10, 1, 'cancelled'),
        (6, 'boom_crash_spike_fade_v1', 2, 1, 'sold'),
    ]:
        store.insert_trade(TradeRecord(contract_id=cid, symbol='R_10', index_value=10,
            direction='CALL', stake=1, duration=1, duration_unit='m',
            strategy_id=family, strategy_variant='evolved_001', profit=profit,
            resolved=resolved, status=status))
    data = profile_controls.catalogue(cfg, store)
    families = {f['id']: {p['id']: p for p in f['profiles']} for f in data['families']}
    trend = families['trend_confluence_v1']['evolved_001']
    assert (trend['trades'], trend['wins'], trend['win_rate'], trend['net_profit']) == (3, 1, 33.3, -0.2)
    assert families['boom_crash_spike_fade_v1']['evolved_001']['win_rate'] == 100
    assert families['trend_confluence_v1']['selective']['win_rate'] is None


def test_manual_choice_does_not_clear_learning_freeze_or_risk(store, cfg):
    generated(store)
    store.save_learning_freeze('trend_confluence_v1', {
        'profile': 'baseline', 'parameters': {'min_signal_score': 60, 'rsi_min': 40, 'rsi_max': 60},
        'ranking': {}, 'durations': {}, 'default_duration': {'duration': 1, 'duration_unit': 'm'},
    })
    before = store.get_daily_state()
    profile_controls.choose_profile(cfg, store, 'trend_confluence_v1', 'evolved_001')
    brain = AIBrain(cfg, store)
    policy, _, report = brain.select_strategy()
    assert policy == 'evolved_001'
    assert report['learning']['frozen'] is True
    assert store.get_daily_state() == before
    profile_controls.choose_profile(cfg, store, 'trend_confluence_v1', 'auto')
    assert brain.select_strategy()[0] == 'baseline'


def test_revision_detects_switch_away_and_back(store, cfg):
    profile_controls.choose_profile(cfg, store, 'trend_confluence_v1', 'baseline')
    before = store.profile_selections()
    profile_controls.choose_profile(cfg, store, 'trend_confluence_v1', 'selective')
    profile_controls.choose_profile(cfg, store, 'trend_confluence_v1', 'baseline')
    assert store.profile_selections() != before


def test_disabled_brain_rejects_choice(store, cfg):
    with pytest.raises(ValueError, match='Enable'):
        profile_controls.choose_profile(replace(cfg, ai_brain_enabled=False), store,
                                        'trend_confluence_v1', 'baseline')


def test_api_requires_csrf_and_validates_payload(store, cfg, monkeypatch):
    from webapp.server import app
    from webapp import settings_store
    @contextmanager
    def isolated():
        yield cfg, store
    monkeypatch.setattr(profile_controls, 'profile_store', isolated)
    monkeypatch.delenv('DASHBOARD_USERNAME', raising=False)
    monkeypatch.delenv('DASHBOARD_PASSWORD', raising=False)
    monkeypatch.delenv('RENDER_EXTERNAL_HOSTNAME', raising=False)
    client = app.test_client()
    payload = {'strategy_id': 'trend_confluence_v1', 'profile': 'selective'}
    assert client.post('/api/strategy-profiles', json=payload).status_code == 403
    client.get('/')
    token = client.get_cookie(settings_store.CSRF_COOKIE).value
    headers = {settings_store.CSRF_HEADER: token}
    assert client.post('/api/strategy-profiles', json=[], headers=headers).status_code == 422
    assert client.post('/api/strategy-profiles', json=payload, headers=headers).status_code == 200
    data = client.get('/api/strategy-profiles').json['data']
    assert next(f for f in data['families'] if f['id'] == 'trend_confluence_v1')['selected'] == 'selective'


@pytest.mark.parametrize('web', [False, True])
def test_switch_during_scan_discards_candidates_before_execution(store, cfg, monkeypatch, web):
    from bot import TradingBot
    from strategy import Signal
    from webapp import bot_service
    from webapp.state import BotState
    monkeypatch.setattr(bot_service, 'STATE', BotState())
    bot = object.__new__(bot_service.WebBot if web else TradingBot)
    bot.cfg, bot.storage = cfg, store
    bot.client = SimpleNamespace(connected=True, connection_generation=1)
    bot._connection_ready = Mock(return_value=True)
    bot._publish_connection = Mock()
    bot._monitor_open_contracts = Mock()
    bot.risk = Mock()
    bot.risk.validation = None
    bot.risk.can_trade.return_value = SimpleNamespace(allowed=True)
    bot.risk.status.return_value = {}
    bot.market = Mock()
    bot.market.next_scan_batch.return_value = {}
    bot.ai_brain = Mock()
    bot.ai_brain.research_state.return_value = {'status': 'test'}
    bot.ai_brain.rank.return_value = [Signal('R_10', 10, 'CALL', 90)]
    bot.ai_brain.model_advisor.status.return_value = {}
    bot.executor = Mock()
    def switch_while_checking_contracts(symbol):
        profile_controls.choose_profile(cfg, store, 'trend_confluence_v1', 'selective')
        return {'CALL'}
    bot.executor.available_contract_types.side_effect = switch_while_checking_contracts
    bot.scan_once()
    bot.executor.execute.assert_not_called()
