"""Persistent, per-market demo qualification; no network or order placement.

The first 100 training, 50 holdout and 50 later live observations are fixed
chronological samples. Failed samples are never replaced with better ones.
Historical replay can fill only train/holdout, never the forward phase.
"""
import hashlib
import json
import math
import time
from pathlib import Path

from backtest import Backtester
from strategy import SelectivePullbackStrategy

STRATEGY = 'selective_pullback_v1'
MINIMUMS = {'train': 100, 'holdout': 50, 'forward': 50}
PAYOUT = 1.75
MAX_AGE = 7 * 86400


def stats(rows, payout=PAYOUT):
    wins = sum(row['won'] == 1 for row in rows)
    n = len(rows)
    p, z = (wins / n if n else 0), 1.96
    lower = ((p + z*z/(2*n) - z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))) /
             (1+z*z/n)) if n else 0.0
    equity = peak = drawdown = 0.0
    for row in rows:
        equity += payout-1 if row['won'] else -1
        peak = max(peak, equity)
        drawdown = max(drawdown, peak-equity)
    return {'count': n, 'wins': wins, 'net_profit': round(equity, 4),
            'drawdown': round(drawdown, 4), 'lower_95': lower}


class AutoUnlock:
    def __init__(self, cfg, store):
        self.cfg, self.store, self.db = cfg, store, store._conn
        root = Path(__file__).resolve().parent
        rules = b''.join((root / name).read_bytes() for name in
                         ('strategy.py', 'auto_unlock.py', 'backtest.py',
                          'indicators.py', 'market_data.py'))
        settings = {key: getattr(cfg, key) for key in
                    ('account_mode', 'currency', 'stake', 'duration', 'duration_unit',
                     'cooldown_seconds', 'ema_slow', 'sr_lookback')}
        self.revision = hashlib.sha256(rules + json.dumps(settings, sort_keys=True).encode()).hexdigest()
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS unlock_markets (
                revision TEXT NOT NULL, symbol TEXT NOT NULL, seeded INTEGER NOT NULL DEFAULT 0,
                approved_at REAL, trade_id_at_approval INTEGER, revoked_reason TEXT,
                PRIMARY KEY(revision,symbol));
            CREATE TABLE IF NOT EXISTS unlock_samples (
                revision TEXT NOT NULL, symbol TEXT NOT NULL, entry_epoch INTEGER NOT NULL,
                exit_epoch INTEGER NOT NULL, direction TEXT NOT NULL, phase TEXT NOT NULL,
                source TEXT NOT NULL, seen_at REAL NOT NULL, won INTEGER,
                PRIMARY KEY(revision,symbol,entry_epoch));
            CREATE TABLE IF NOT EXISTS unlock_events (
                id INTEGER PRIMARY KEY, revision TEXT NOT NULL, symbol TEXT NOT NULL,
                at REAL NOT NULL, event TEXT NOT NULL, reason TEXT NOT NULL);
        ''')

    def ensure_market(self, symbol):
        self.db.execute('INSERT OR IGNORE INTO unlock_markets(revision,symbol) VALUES (?,?)',
                        (self.revision, symbol))
        self.db.commit()

    def _rows(self, symbol):
        return self.db.execute('''SELECT * FROM unlock_samples WHERE revision=? AND symbol=?
                                  ORDER BY entry_epoch''', (self.revision, symbol)).fetchall()

    def _state(self, symbol):
        return self.db.execute('SELECT * FROM unlock_markets WHERE revision=? AND symbol=?',
                               (self.revision, symbol)).fetchone()

    def _revoke(self, symbol, reason):
        state = self._state(symbol)
        if state and not state['revoked_reason']:
            self.db.execute('UPDATE unlock_markets SET revoked_reason=? WHERE revision=? AND symbol=?',
                            (reason, self.revision, symbol))
            self.db.execute('INSERT INTO unlock_events(revision,symbol,at,event,reason) VALUES (?,?,?,?,?)',
                            (self.revision, symbol, time.time(), 'relocked', reason))
            self.db.commit()

    def assess(self, symbol, payout=PAYOUT):
        out = {'symbol': symbol, 'eligible': False, 'reason': 'Collecting validation evidence',
               'required': dict(MINIMUMS), 'phases': {p: stats([]) for p in MINIMUMS}}
        if (self.cfg.account_mode != 'demo' or not symbol or
                symbol.upper().startswith(('BOOM', 'CRASH'))):
            out['reason'] = 'Only validated non-Boom/Crash demo markets are eligible'
            return out
        if not isinstance(payout, (int, float)) or not math.isfinite(payout) or payout < PAYOUT:
            out['reason'] = 'Current payout is below the validated 1.75x minimum'
            return out
        state = self._state(symbol)
        if state and state['revoked_reason']:
            out['reason'] = state['revoked_reason']
            return out
        groups = {p: [] for p in MINIMUMS}
        busy_until, last_phase = 0, 0
        # Count each observation at most once, without overlapping contracts.
        for row in self._rows(symbol):
            phase = row['phase']
            if (phase not in groups or row['won'] not in (0, 1) or
                    row['direction'] not in ('CALL', 'PUT') or
                    row['source'] not in ('history', 'live') or
                    row['exit_epoch'] - row['entry_epoch'] != 180 or
                    row['entry_epoch'] < busy_until or row['exit_epoch'] > time.time()):
                continue
            order = list(MINIMUMS).index(phase)
            if order < last_phase:
                continue
            if row['source'] == 'live' and not row['seen_at'] < row['entry_epoch']:
                continue
            if phase == 'forward' and (row['source'] != 'live' or
                    not groups['holdout'] or row['seen_at'] < groups['holdout'][-1]['exit_epoch']):
                continue
            busy_until, last_phase = row['exit_epoch'], order
            groups[phase].append(row)
        for phase, minimum in MINIMUMS.items():
            # First fixed block only: never select the best rolling sample.
            out['phases'][phase] = stats(groups[phase][:minimum], payout)
        for phase, minimum in MINIMUMS.items():
            measured = out['phases'][phase]
            if measured['count'] < minimum:
                out['reason'] = f"{phase}: {measured['count']}/{minimum} non-overlapping outcomes"
                return out
            if (measured['net_profit'] <= 0 or
                    (phase != 'train' and (measured['lower_95'] <= 1/payout or measured['drawdown'] > 5))):
                out['reason'] = f'{phase} failed profit/confidence/drawdown validation'
                return out
        now = time.time()
        if now - groups['forward'][49]['exit_epoch'] > MAX_AGE:
            out['reason'] = 'Forward evidence expired; new strategy review required'
            self._revoke(symbol, out['reason'])
            return out
        if state and state['approved_at'] is not None:
            if now - state['approved_at'] > MAX_AGE:
                self._revoke(symbol, 'Approval expired; new strategy review required')
                out['reason'] = 'Approval expired; new strategy review required'
                return out
            results = self.db.execute('''SELECT profit FROM trades WHERE strategy_id=? AND symbol=?
                AND id>? AND resolved=1 AND profit IS NOT NULL ORDER BY id DESC LIMIT 10''',
                (STRATEGY, symbol, state['trade_id_at_approval'])).fetchall()
            if len(results) >= 5 and sum(r['profit'] for r in results) <= 0:
                self._revoke(symbol, 'Settled demo performance deteriorated; market relocked')
                out['reason'] = 'Settled demo performance deteriorated; market relocked'
                return out
        if len(groups['forward']) >= 70 and stats(groups['forward'][-20:], payout)['net_profit'] <= 0:
            self._revoke(symbol, 'Recent observations deteriorated; market relocked')
            out['reason'] = 'Recent observations deteriorated; market relocked'
            return out
        if not state or state['approved_at'] is None:
            self.ensure_market(symbol)
            last_trade = self.db.execute('SELECT COALESCE(MAX(id),0) FROM trades').fetchone()[0]
            self.db.execute('''UPDATE unlock_markets SET approved_at=?,trade_id_at_approval=?
                               WHERE revision=? AND symbol=?''',
                            (now, last_trade, self.revision, symbol))
            self.db.execute('INSERT INTO unlock_events(revision,symbol,at,event,reason) VALUES (?,?,?,?,?)',
                            (self.revision, symbol, now, 'unlocked', 'All three fixed validation phases passed'))
            self.db.commit()
        out.update(eligible=True, reason='Validated for demo entries; current quote and risk checks still apply')
        return out

    def summary(self):
        markets = [self.assess(row['symbol']) for row in self.db.execute(
            'SELECT symbol FROM unlock_markets WHERE revision=? ORDER BY symbol', (self.revision,)).fetchall()]
        return {'enabled': True, 'revision': self.revision[:12], 'markets': markets,
                'unlocked_markets': [m['symbol'] for m in markets if m['eligible']],
                'required': dict(MINIMUMS)}

    def _phase(self, symbol):
        rows = self._rows(symbol)
        for phase in ('train', 'holdout'):
            selected = [r for r in rows if r['phase'] == phase]
            if len(selected) < MINIMUMS[phase]:
                return phase
            if any(r['won'] is None for r in selected):
                return None
        # Later data may be gathered even when history fails; it cannot unlock
        # unless the fixed historical blocks also pass assess().
        return 'forward'

    def _insert(self, symbol, entry, direction, phase, source, seen_at, won=None):
        self.db.execute('''INSERT OR IGNORE INTO unlock_samples
            (revision,symbol,entry_epoch,exit_epoch,direction,phase,source,seen_at,won)
            VALUES (?,?,?,?,?,?,?,?,?)''',
            (self.revision,symbol,entry,entry+180,direction,phase,source,seen_at,won))

    def seed_history(self, symbol, series):
        if symbol.upper().startswith(('BOOM', 'CRASH')):
            return
        self.ensure_market(symbol)
        if self._state(symbol)['seeded']:
            return
        now = time.time()
        frames = {key: value.completed(now) for key, value in series.items()}
        result = Backtester(self.cfg, payout_multiple=PAYOUT,
                            strategy=SelectivePullbackStrategy(self.cfg)).run(
            symbol, frames['1m'], frames['5m'], frames['1h'], duration_minutes=3)
        for trade in result.trades:
            phase = self._phase(symbol)
            if phase not in ('train', 'holdout'):
                break
            self._insert(symbol, trade.entry_epoch, trade.direction, phase, 'history', now, int(trade.won))
        self.db.execute('UPDATE unlock_markets SET seeded=1 WHERE revision=? AND symbol=?',
                        (self.revision, symbol))
        self.db.commit()

    def record_signal(self, signal, now=None):
        now = time.time() if now is None else now
        if (not signal.actionable or signal.strategy_id != STRATEGY or
                signal.contract_type not in (None, 'CALL', 'PUT') or
                signal.symbol.upper().startswith(('BOOM', 'CRASH')) or
                signal.candle_epoch is None or not 0 <= now-signal.candle_epoch-60 < 60):
            return
        self.ensure_market(signal.symbol)
        # Observe before entry: the next whole minute after this decision.
        entry = (int(now)//60 + 1)*60
        rows = self._rows(signal.symbol)
        if rows and entry < rows[-1]['exit_epoch'] + self.cfg.cooldown_seconds:
            return
        phase = self._phase(signal.symbol)
        if phase:
            self._insert(signal.symbol, entry, signal.direction, phase, 'live', now)
            self.db.commit()

    def resolve(self, symbol, candles, now=None):
        now = time.time() if now is None else now
        by_epoch = {c.epoch: c for c in candles if c.epoch+60 <= now}
        for row in self._rows(symbol):
            if row['won'] is not None or row['exit_epoch'] > now:
                continue
            bars = [by_epoch.get(epoch) for epoch in range(row['entry_epoch'],row['exit_epoch'],60)]
            if any(b is None or not math.isfinite(b.open) or not math.isfinite(b.close) for b in bars):
                continue
            entry, exit_price = bars[0].open, bars[-1].close
            won = exit_price > entry if row['direction'] == 'CALL' else exit_price < entry
            self.db.execute('''UPDATE unlock_samples SET won=? WHERE revision=? AND symbol=?
                               AND entry_epoch=? AND won IS NULL''',
                            (int(won),self.revision,symbol,row['entry_epoch']))
        self.db.commit()
