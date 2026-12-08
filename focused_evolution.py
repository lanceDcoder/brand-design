"""Bounded research around promising markets; unseen forward data gates entries.

Historical validation chooses one candidate. Later candles, arriving after that
choice, decide promotion. Simulated returns are estimates, never broker P/L.
Multiplier contracts deliberately have no fixed-expiry simulation substitute.
"""
import math
import threading
import time
from collections import deque
from dataclasses import replace

from backtest import Backtester
from logger_config import get_logger
from storage import Storage, payout_estimates_from_db
from strategy import strategy_for_market

log = get_logger('focused_evolution')
PARAMETERS = ('min_signal_score', 'rsi_min', 'rsi_max')


def assumptions(cfg):
    return {key: getattr(cfg, key) for key in (
        'deriv_strategy_mode', 'ema_fast', 'ema_mid', 'ema_slow', 'rsi_period',
        'sr_lookback', 'sr_proximity_atr', 'require_htf_confirmation',
        'require_candle_confirmation', 'cooldown_seconds', 'duration',
        'duration_unit', 'stake')}


def lower_bound(wins, count):
    if not count:
        return 0.0
    p, z = wins / count, 1.96
    return (p + z*z/(2*count) - z*math.sqrt(p*(1-p)/count + z*z/(4*count*count))) / (1+z*z/count)


def shortlist(store, family):
    """At most three market/direction pairs; samples below eight cannot lead."""
    rows = []
    for key, row in store.resolved_trade_performance(family).items():
        if row['trades'] < 8:
            continue
        symbol, direction = key.rsplit(':', 1)
        rows.append({'symbol': symbol, 'direction': direction, **row})
    # Prefer positive observed returns, then conservative win evidence. These
    # are research priorities, not permission to place orders.
    rows.sort(key=lambda r: (r['flat_net_profit'] > 0,
                            r['flat_net_profit'] / max(.01, r['base_stake_total']),
                            lower_bound(r['wins'], r['trades'])), reverse=True)
    positive = [r for r in rows if r['flat_net_profit'] > 0]
    return (positive or rows)[:3]


def promising_parent(store, family, fallback='baseline'):
    stats = store.resolved_policy_performance(family)
    eligible = {k: v for k, v in stats.items() if v['trades'] >= 20}
    if not eligible:
        return fallback
    return max(eligible, key=lambda k: (
        eligible[k]['flat_net_profit'] / max(.01, eligible[k]['flat_stake_total']),
        lower_bound(eligible[k]['wins'], eligible[k]['trades'])))


def mutate(parameters, attempt):
    # Deterministic, bounded trials; never alter the deployed parent's settings.
    changes = [('min_signal_score', 5), ('rsi_min', 2), ('rsi_max', -2),
               ('min_signal_score', -5), ('rsi_min', -2), ('rsi_max', 2)]
    key, delta = changes[attempt % len(changes)]
    child = dict(parameters)
    child[key] += delta
    child['min_signal_score'] = max(40, min(90, child['min_signal_score']))
    child['rsi_min'] = max(35., min(65., child['rsi_min']))
    child['rsi_max'] = max(55., min(85., child['rsi_max']))
    if child['rsi_max'] - child['rsi_min'] < 8:
        return dict(parameters)
    return child


def metrics(result):
    return {'trades': result.n, 'wins': result.wins, 'win_rate': result.win_rate,
            'net_profit': round(result.net_profit, 2),
            'drawdown': round(result.max_drawdown, 2)}


def forward_passes(child, parent, payout, stake):
    return (child['trades'] >= 30 and parent['trades'] >= 20
            and child['win_rate'] >= parent['win_rate'] + 2
            and child['net_profit'] > 0
            and lower_bound(child['wins'], child['trades']) > 1 / payout
            and child['drawdown'] <= max(3 * stake, child['net_profit'] * 1.5))


class DirectionOnly:
    """Replay only the shortlisted direction with the actual strategy logic."""
    def __init__(self, strategy, direction):
        self.strategy, self.direction = strategy, direction
        self.cfg = strategy.cfg

    def evaluate(self, *args, **kwargs):
        signal = self.strategy.evaluate(*args, **kwargs)
        if signal.direction != self.direction:
            signal.direction, signal.contract_type = 'NONE', None
        return signal


class FocusedEvolution:
    def __init__(self, cfg, store):
        self.cfg, self.store = cfg, store
        self._lock = threading.Lock()
        self._queue = deque()
        self._pending = set()
        self._thread = None
        self._closing = False

    def enabled(self, family):
        return self.store.profile_selections().get(family, {}).get('profile') == 'focused'

    def any_enabled(self):
        return any(r['profile'] == 'focused' for r in self.store.profile_selections().values())

    def summary(self, family):
        return {'enabled': self.enabled(family), 'markets': shortlist(self.store, family),
                'studies': self.store.focus_states(family),
                'note': ('Multiplier profit replay is unavailable; focused mode holds entries.'
                         if family == 'boom_crash_spike_fade_v1' else
                         'Only candidates passing historical and unseen forward checks may trade.')}

    def approval(self, family, symbol):
        state = self.store.focus_states(family).get(symbol, {})
        approval = state.get('approved')
        if not approval:
            return None
        if approval.get('assumptions') != assumptions(self.cfg):
            return None
        frozen = self.store.learning_freeze(family)
        if not frozen and time.time() - approval['approved_at'] > 86400:
            return None
        if not any(r['symbol'] == symbol and r['direction'] == approval['direction']
                   for r in shortlist(self.store, family)) and not frozen:
            return None
        # Recent real outcomes can revoke eligibility; retain the research record.
        rows = self.store._conn.execute(
            '''SELECT profit FROM trades WHERE strategy_id=? AND symbol=?
               AND strategy_variant=? AND resolved=1 AND profit IS NOT NULL
               AND status IN ('won','lost','sold') AND id>? ORDER BY id DESC LIMIT 20''',
            (family, symbol, approval['profile'], approval['trade_id_at_promotion'])).fetchall()
        if len(rows) >= 8 and sum(r['profit'] for r in rows) <= 0:
            return None
        return approval

    def allows(self, signal):
        if not self.enabled(signal.strategy_id):
            return True
        approval = self.approval(signal.strategy_id, signal.symbol)
        return bool(approval and signal.strategy_variant == approval['profile']
                    and signal.direction == approval['direction'])

    def schedule(self, symbol, series, parent, parent_cfg):
        family = strategy_for_market(symbol, parent_cfg).strategy_id
        if not self.enabled(family) or self.store.learning_freeze(family):
            return
        focus = next((r for r in shortlist(self.store, family) if r['symbol'] == symbol), None)
        if not focus or family == 'boom_crash_spike_fade_v1' or self.cfg.duration_unit != 'm':
            return
        candles = {k: list(v.completed()) for k, v in series.items()}
        if not candles['1m']:
            return
        latest = candles['1m'][-1].epoch
        old = self.store.focus_states(family).get(symbol, {})
        if latest - old.get('checked_epoch', 0) < 1800:
            return
        key = (family, symbol)
        with self._lock:
            if self._closing or key in self._pending or len(self._pending) >= 3:
                return
            self._pending.add(key)
            self._queue.append((family, symbol, focus['direction'], parent,
                                parent_cfg, candles, self.store.profile_selections().get(family)))
            if not self._thread or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._worker, daemon=True,
                                                name='focused-evolution')
                self._thread.start()

    def _worker(self):
        # Own SQLite connection: background research never commits the engine's transaction.
        store = Storage(self.cfg.db_path, '', self.cfg.trading_day_timezone)
        try:
            while True:
                with self._lock:
                    if self._closing or not self._queue:
                        self._thread = None
                        return
                    job = self._queue.popleft()
                family, symbol = job[:2]
                try:
                    self._review(store, *job)
                except Exception as exc:
                    log.warning('Focused review failed for %s: %s', symbol, exc)
                finally:
                    with self._lock:
                        self._pending.discard((family, symbol))
        finally:
            store.close()

    def _review(self, store, family, symbol, direction, parent, parent_cfg, candles, selection):
        def current():
            return (not self._closing and not store.learning_freeze(family)
                    and store.profile_selections().get(family) == selection)
        if not current():
            return
        c1, c5, ch = candles['1m'], candles['5m'], candles['1h']
        latest = c1[-1].epoch
        state = store.focus_states(family).get(symbol, {})
        state['checked_epoch'] = latest
        trial = state.get('trial')
        if trial and (trial['direction'] != direction or c1[0].epoch > trial['after_epoch']
                      or trial.get('assumptions') != assumptions(parent_cfg)):
            state['trial'] = trial = None
            state['reason'] = 'Forward window expired or research direction changed; starting a new trial.'
        estimates = payout_estimates_from_db(self.cfg.db_path, symbol)
        duration = self.cfg.duration if self.cfg.duration in (1, 2, 3, 5) else 1
        estimate = estimates.get(duration, {})
        payout = min(1.75, float(estimate.get('payout_multiple', 1.75)))
        if not trial:
            attempt = state.get('attempt', 0)
            params = {k: getattr(parent_cfg, k) for k in PARAMETERS}
            child_params = mutate(params, attempt)
            state['attempt'] = attempt + 1
            child_cfg = replace(parent_cfg, **child_params)
            def study(cfg):
                strategy = DirectionOnly(strategy_for_market(symbol, cfg), direction)
                return Backtester(cfg, payout, strategy).run_duration_study(symbol, c1, c5, ch)[duration]
            base, child = study(parent_cfg), study(child_cfg)
            state.update(parent=parent, direction=direction,
                         historical={'parent': base, 'candidate': child}, parameters=child_params)
            passes = (child_params != params and child['train_trades'] >= 12
                      and child['validation_trades'] >= 12 and base['validation_trades'] >= 12
                      and child['train_net_profit'] > 0 and child['validation_net_profit'] > 0
                      and child['validation_win_rate'] >= base['validation_win_rate'] + 2)
            if passes:
                state['trial'] = {'parent': parent, 'parent_parameters': params,
                                  'parameters': child_params, 'direction': direction,
                                  'duration': duration, 'payout': payout, 'after_epoch': latest,
                                  'assumptions': assumptions(parent_cfg)}
                state.update(stage='awaiting_forward',
                             reason='Historical checks passed. Waiting for at least 30 candidate and 20 parent trades on later candles.')
            else:
                state.update(stage='historical_rejected', trial=None,
                             reason='Candidate did not improve win rate with sufficient samples and positive train/validation profit. Next bounded variation will be tested on newer data.')
        else:
            duration, payout = trial['duration'], trial['payout']
            first = next((i for i, c in enumerate(c1) if c.epoch > trial['after_epoch']), len(c1))
            def replay(parameters):
                cfg = replace(parent_cfg, **parameters)
                strategy = DirectionOnly(strategy_for_market(symbol, cfg), trial['direction'])
                return metrics(Backtester(cfg, payout, strategy).run(
                    symbol, c1, c5, ch, initial_balance=0,
                    duration_minutes=duration, start_index=first))
            base, child = replay(trial['parent_parameters']), replay(trial['parameters'])
            state['forward'] = {'parent': base, 'candidate': child}
            if child['trades'] >= 30 and base['trades'] >= 20:
                if forward_passes(child, base, payout, parent_cfg.stake) and int(estimate.get('samples', 0)) >= 5:
                    if not current():
                        return
                    generated = store.adaptive_strategy_profiles(family)
                    if len(generated) >= 64:
                        state.update(stage='capacity_reached', reason='Research profile limit reached; no new promotion.')
                    else:
                        generation = max((r['generation'] for r in generated), default=0) + 1
                        profile = f'evolved_{generation:03d}'
                        store.save_adaptive_strategy_profile(family, profile, trial['parameters'], trial['parent'], generation)
                        max_id = store._conn.execute('SELECT COALESCE(MAX(id),0) FROM trades').fetchone()[0]
                        state['approved'] = {'profile': profile, 'duration': duration,
                                             'direction': trial['direction'], 'approved_at': time.time(),
                                             'assumptions': assumptions(parent_cfg),
                                             'trade_id_at_promotion': max_id, 'forward': child}
                        state.update(stage='promoted', reason=f'{profile} passed later-data checks; eligible for guarded demo entries.')
                    state['trial'] = None
                else:
                    state.update(stage='forward_rejected', trial=None,
                                 reason='Later-data win rate, profitability, confidence, drawdown or payout evidence failed. No promotion.')
            else:
                state.update(stage='awaiting_forward', reason='Still collecting later candles for the fixed candidate and parent comparison.')
        if current():
            store.save_focus_state(family, symbol, state)
            log.info('Focused review %s/%s: %s', family, symbol, state['stage'])

    def close(self):
        with self._lock:
            self._closing = True
            self._queue.clear()
            thread = self._thread
        if thread and thread.is_alive():
            thread.join()
