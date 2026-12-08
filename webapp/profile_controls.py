"""Persist profile choices independently from the running engine connection."""
from contextlib import contextmanager

from ai_brain import AIBrain
from config import load_config
from storage import Storage
from strategy import strategy_for_market
from focused_evolution import FocusedEvolution


FAMILIES = {
    'selective_pullback_v1': 'Selective pullback (observation only)',
    'trend_confluence_v1': 'Trend',
    'boom_crash_spike_fade_v1': 'Boom / Crash',
    'deriv_grid_range_v1': 'Grid',
    'deriv_dca_pullback_v1': 'DCA',
}


@contextmanager
def profile_store():
    cfg = load_config(require_credentials=False)
    store = Storage(cfg.db_path, '', cfg.trading_day_timezone)
    try:
        yield cfg, store
    finally:
        store.close()


def catalogue(cfg, store):
    selections = store.profile_selections()
    active = {strategy_for_market('R_10', cfg).strategy_id,
              strategy_for_market('BOOM600', cfg).strategy_id}
    families = []
    for family, label in FAMILIES.items():
        generated = store.adaptive_strategy_profiles(family)
        stats = store.resolved_policy_performance(family)
        if family not in active and not generated and not stats:
            continue
        available = [*AIBrain.PROFILES, *(r['profile_id'] for r in generated)]
        profiles = []
        for profile in dict.fromkeys([*available, *stats]):
            row = stats.get(profile, {})
            count, wins = int(row.get('trades', 0)), int(row.get('wins', 0))
            profiles.append({'id': profile, 'trades': count, 'wins': wins,
                             'win_rate': round(100 * wins / count, 1) if count else None,
                             'net_profit': round(row.get('net_profit', 0), 2),
                             'available': profile in available})
        freeze = store.learning_freeze(family)
        families.append({'id': family, 'label': label, 'active': family in active,
                         'selected': selections.get(family, {}).get('profile', 'auto'),
                         'frozen': freeze is not None,
                         'frozen_profile': freeze.get('profile') if freeze else None,
                         'focus': FocusedEvolution(cfg, store).summary(family),
                         'profiles': profiles})
    return {'families': families, 'brain_enabled': cfg.ai_brain_enabled,
            'basis': 'All settled trades; wins have positive profit. Shadow trades excluded.'}


def choose_profile(cfg, store, family, profile):
    if not isinstance(family, str) or family not in FAMILIES:
        raise ValueError('Unknown strategy family.')
    available = {*AIBrain.PROFILES,
                 *(r['profile_id'] for r in store.adaptive_strategy_profiles(family))}
    if not isinstance(profile, str) or profile not in available | {'auto', 'focused'}:
        raise ValueError('Unknown profile for this strategy family.')
    if not cfg.ai_brain_enabled:
        raise ValueError('Enable the AI brain before switching profiles.')
    store.save_profile_selection(family, profile)
