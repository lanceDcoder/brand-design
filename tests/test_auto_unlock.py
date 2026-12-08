"""Automatic promotion must require evidence, survive restart, and fail closed."""
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from config import Config
from risk_manager import RiskManager
from storage import Storage
from strategy import Signal
from trade_executor import TradeExecutor
from auto_unlock import AutoUnlock


@pytest.fixture
def context(tmp_path):
    cfg = Config(app_id='test', api_token='test', deriv_strategy_mode='selective_pullback',
                 selective_auto_unlock=True, duration=3, max_open_contracts=1,
                 loss_cooldown_minutes=0, ai_brain_enabled=False,
                 db_path=str(tmp_path/'test.db'), csv_path='')
    store = Storage(cfg.db_path, '', 'UTC')
    yield cfg, store
    store.close()


def evidence(gate, symbol='R_10', train=100, holdout=50, forward=50, wins=True):
    """Synthetic fixtures go only into pytest's temporary database."""
    now = int(time.time())
    gate.ensure_market(symbol)
    epoch = now - 100000
    for phase, count, source in [('train',train,'history'), ('holdout',holdout,'history'), ('forward',forward,'live')]:
        for i in range(count):
            gate.db.execute('''INSERT INTO unlock_samples
                (revision,symbol,entry_epoch,exit_epoch,direction,phase,source,seen_at,won)
                VALUES (?,?,?,?,?,?,?,?,?)''',
                (gate.revision,symbol,epoch,epoch+180,'CALL',phase,source,epoch-1,int(wins)))
            epoch += 240
    gate.db.commit()


def test_single_signal_cannot_unlock(context):
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    evidence(gate, train=1, holdout=0, forward=0)
    assert not gate.assess('R_10')['eligible']
    assert not RiskManager(cfg, store).can_trade(symbol='R_10').allowed


def test_full_evidence_unlocks_only_that_market_and_survives_restart(context):
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    evidence(gate)
    assert gate.assess('R_10')['eligible']
    again = AutoUnlock(cfg, store)
    assert again.assess('R_10')['eligible']
    assert not again.assess('R_25')['eligible']
    assert not again.assess('BOOM600')['eligible']
    assert RiskManager(cfg, store).can_trade(symbol='R_10').allowed
    reopened = Storage(cfg.db_path, '', 'UTC')
    try:
        assert AutoUnlock(cfg, reopened).assess('R_10')['eligible']
        assert reopened._conn.execute("SELECT COUNT(*) FROM unlock_events WHERE event='unlocked'").fetchone()[0] == 1
    finally:
        reopened.close()


@pytest.mark.parametrize('counts', [(99,50,50),(100,49,50),(100,50,49)])
def test_every_sample_minimum_is_required(context, counts):
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    evidence(gate,train=counts[0],holdout=counts[1],forward=counts[2])
    assert not gate.assess('R_10')['eligible']


def test_losing_evidence_and_historical_forward_data_are_rejected(context):
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    evidence(gate,wins=False)
    assert not gate.assess('R_10')['eligible']
    evidence(gate,symbol='R_25')
    gate.db.execute("UPDATE unlock_samples SET source='history' WHERE symbol='R_25' AND phase='forward'")
    gate.db.commit()
    assert not gate.assess('R_25')['eligible']


def test_overlapping_samples_do_not_count(context):
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    evidence(gate)
    gate.db.execute("UPDATE unlock_samples SET exit_epoch=entry_epoch+100000 WHERE phase='holdout'")
    gate.db.commit()
    assert not gate.assess('R_10')['eligible']


def test_revision_change_relocks(context):
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    evidence(gate)
    assert gate.assess('R_10')['eligible']
    gate.revision = 'different-code'
    assert not gate.assess('R_10')['eligible']


def test_expiry_relocks_without_refreshing_approval(context, monkeypatch):
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    evidence(gate)
    assert gate.assess('R_10')['eligible']
    future = time.time()+8*86400
    monkeypatch.setattr('auto_unlock.time.time', lambda: future)
    assert not gate.assess('R_10')['eligible']
    assert not gate.assess('R_10')['eligible']


def test_live_predictions_use_future_entry_and_resolve_only_at_expiry(context):
    from market_data import Candle
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    now = 1800000025
    sig = Signal('R_10',10,'CALL',100,candle_epoch=1799999940,
                 strategy_id='selective_pullback_v1',selected_duration=3)
    gate.record_signal(sig, now=now)
    gate.record_signal(sig, now=now)  # deduplicated / no overlapping observation
    row = gate.db.execute('SELECT * FROM unlock_samples').fetchone()
    assert row['entry_epoch'] > now
    assert gate.db.execute('SELECT COUNT(*) FROM unlock_samples').fetchone()[0] == 1
    bars = [Candle(row['entry_epoch']+i*60,100,102,99,101) for i in range(3)]
    gate.resolve('R_10',bars,now=row['exit_epoch']-1)
    assert gate.db.execute('SELECT won FROM unlock_samples').fetchone()[0] is None
    gate.resolve('R_10',bars,now=row['exit_epoch'])
    assert gate.db.execute('SELECT won FROM unlock_samples').fetchone()[0] == 1


def test_unlock_does_not_bypass_loss_limits(context):
    cfg, store = context
    risk = RiskManager(cfg, store)
    evidence(risk.validation)
    store.set_consecutive_losses(3)
    assert risk.can_trade(symbol='R_10').code == 'consecutive_losses'
    store.set_consecutive_losses(0)
    store.add_realised_pnl(-5)
    assert risk.can_trade(symbol='R_10').code == 'daily_loss_limit'


def executor(context):
    cfg, store = context
    risk = RiskManager(cfg, store)
    evidence(risk.validation)
    client = MagicMock(connected=True, account_type='demo', connection_generation=1)
    client.contracts_for.return_value = [{'contract_type':'CALL'}]
    client.proposal.return_value = {'id':'p','ask_price':1,'payout':1.8,'spot':100}
    client.buy_contract.return_value = {'contract_id':123,'buy_price':1,'payout':1.8}
    sig = Signal('R_10',10,'CALL',100,candle_epoch=int(time.time()//60)*60-60,
                 strategy_id='selective_pullback_v1',selected_duration=3)
    return TradeExecutor(client,cfg,risk,store),client,sig


def test_eligible_signal_automatically_reaches_buy(context):
    ex,client,sig = executor(context)
    assert ex.execute(sig,sig.symbol).ok
    client.buy_contract.assert_called_once_with('p',1.0)


@pytest.mark.parametrize('payout', [1.5,float('nan'),float('inf'),None])
def test_bad_current_payout_blocks_buy(context,payout):
    ex,client,sig = executor(context)
    client.proposal.return_value['payout'] = payout
    assert not ex.execute(sig,sig.symbol).ok
    client.buy_contract.assert_not_called()


def test_stale_signal_and_connection_change_block_buy(context):
    ex,client,sig = executor(context)
    sig.candle_epoch -= 180
    assert not ex.execute(sig,sig.symbol).ok
    client.buy_contract.assert_not_called()
    sig.candle_epoch += 180
    def proposal(**kwargs):
        client.connection_generation += 1
        return {'id':'p','ask_price':1,'payout':1.8}
    client.proposal.side_effect = proposal
    assert not ex.execute(sig,sig.symbol).ok
    client.buy_contract.assert_not_called()


def test_risk_change_during_quote_blocks_buy(context):
    ex, client, sig = executor(context)
    def quote(**kwargs):
        ex.storage.set_consecutive_losses(3)
        return {'id':'p','ask_price':1,'payout':1.8}
    client.proposal.side_effect = quote
    assert not ex.execute(sig,sig.symbol).ok
    client.buy_contract.assert_not_called()


@pytest.mark.parametrize('field,value', [('account_type','real'), ('connected',False)])
def test_account_guard_blocks_buy(context, field, value):
    ex, client, sig = executor(context)
    setattr(client, field, value)
    assert not ex.execute(sig,sig.symbol).ok
    client.buy_contract.assert_not_called()


def test_observations_progress_through_all_phases_without_manual_unlock(context, monkeypatch):
    from market_data import Candle
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    start = int(time.time()//60)*60 - 200*600
    clock = [start]
    monkeypatch.setattr('auto_unlock.time.time', lambda: clock[0])
    for i in range(200):
        clock[0] = start+i*600+1
        sig = Signal('R_10',10,'CALL',100,candle_epoch=start+i*600-60,
                     strategy_id='selective_pullback_v1',selected_duration=3)
        gate.record_signal(sig)
        row = gate._rows('R_10')[-1]
        assert row['won'] is None
        clock[0] = row['exit_epoch']
        bars = [Candle(row['entry_epoch']+j*60,100,102,99,101) for j in range(3)]
        gate.resolve('R_10',bars)
        assert gate.assess('R_10')['eligible'] == (i == 199)
    assert {p:s['count'] for p,s in gate.assess('R_10')['phases'].items()} == {'train':100,'holdout':50,'forward':50}


def test_later_observation_losses_relock_persistently(context):
    cfg, store = context
    gate = AutoUnlock(cfg, store)
    evidence(gate)
    assert gate.assess('R_10')['eligible']
    last = gate._rows('R_10')[-1]['entry_epoch']
    for i in range(20):
        entry = last+(i+1)*240
        gate._insert('R_10',entry,'CALL','forward','live',entry-1,0)
    store._conn.commit()
    assert 'deteriorated' in gate.assess('R_10')['reason']
    assert not AutoUnlock(cfg,store).assess('R_10')['eligible']


def test_historical_seed_cannot_fill_forward_or_repeat(context, monkeypatch):
    cfg, store = context
    gate = AutoUnlock(cfg,store)
    start = int(time.time())-100000
    replay = MagicMock()
    replay.return_value.run.return_value.trades = [
        SimpleNamespace(entry_epoch=start+i*240, direction='CALL', won=True) for i in range(200)]
    monkeypatch.setattr('auto_unlock.Backtester',replay)
    series = {key:MagicMock() for key in ('1m','5m','1h')}
    gate.seed_history('R_10',series)
    gate.seed_history('R_10',series)
    replay.assert_called_once()
    assert len(gate._rows('R_10')) == 150
    assert not gate.assess('R_10')['eligible']
    assert gate.assess('R_10')['phases']['forward']['count'] == 0


def test_settled_losses_relock(context):
    from storage import TradeRecord
    cfg, store = context
    gate = AutoUnlock(cfg,store)
    evidence(gate)
    assert gate.assess('R_10')['eligible']
    for i in range(5):
        store.insert_trade(TradeRecord(contract_id=1000+i, symbol='R_10',index_value=10,direction='CALL',
            stake=1,duration=3,duration_unit='m',status='lost',profit=-1,resolved=1,
            strategy_id='selective_pullback_v1'))
    assert 'deteriorated' in gate.assess('R_10')['reason']
    assert not gate.assess('R_10')['eligible']
