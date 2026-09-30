"""Configurable Forex Symbol Registry with canonical vs. broker symbol mapping."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Dict, List, Optional


@dataclass(frozen=True)
class SymbolSpec:
    canonical_symbol: str
    broker_symbol: str
    base_currency: str
    quote_currency: str
    category: str  # MAJOR | CROSS | CUSTOM
    digits: int
    point: float
    pip_size: float
    tick_size: float
    tick_value: float  # Value of 1 tick_size move per 1.0 standard lot in account currency (USD)
    contract_size: float = 100000.0
    min_volume: float = 0.01
    max_volume: float = 100.0
    volume_step: float = 0.01
    default_price: float = 1.10000
    max_spread_pips: float = 2.5
    enabled: bool = True


DEFAULT_FOREX_SYMBOLS: List[SymbolSpec] = [
    # 7 Major Pairs
    SymbolSpec("EURUSD", "EURUSD", "EUR", "USD", "MAJOR", 5, 0.00001, 0.0001, 0.00001, 1.0, 100000.0, 0.01, 100.0, 0.01, 1.08450, 1.5),
    SymbolSpec("GBPUSD", "GBPUSD", "GBP", "USD", "MAJOR", 5, 0.00001, 0.0001, 0.00001, 1.0, 100000.0, 0.01, 100.0, 0.01, 1.26820, 1.8),
    SymbolSpec("USDJPY", "USDJPY", "USD", "JPY", "MAJOR", 3, 0.001, 0.01, 0.001, 0.66, 100000.0, 0.01, 100.0, 0.01, 151.420, 1.6),
    SymbolSpec("USDCHF", "USDCHF", "USD", "CHF", "MAJOR", 5, 0.00001, 0.0001, 0.00001, 1.12, 100000.0, 0.01, 100.0, 0.01, 0.88940, 1.8),
    SymbolSpec("AUDUSD", "AUDUSD", "AUD", "USD", "MAJOR", 5, 0.00001, 0.0001, 0.00001, 1.0, 100000.0, 0.01, 100.0, 0.01, 0.65380, 1.8),
    SymbolSpec("USDCAD", "USDCAD", "USD", "CAD", "MAJOR", 5, 0.00001, 0.0001, 0.00001, 0.74, 100000.0, 0.01, 100.0, 0.01, 1.35780, 1.9),
    SymbolSpec("NZDUSD", "NZDUSD", "NZD", "USD", "MAJOR", 5, 0.00001, 0.0001, 0.00001, 1.0, 100000.0, 0.01, 100.0, 0.01, 0.60120, 2.0),
    # 13 Cross Pairs
    SymbolSpec("EURGBP", "EURGBP", "EUR", "GBP", "CROSS", 5, 0.00001, 0.0001, 0.00001, 1.27, 100000.0, 0.01, 100.0, 0.01, 0.85510, 2.0),
    SymbolSpec("EURJPY", "EURJPY", "EUR", "JPY", "CROSS", 3, 0.001, 0.01, 0.001, 0.66, 100000.0, 0.01, 100.0, 0.01, 164.210, 2.2),
    SymbolSpec("EURCHF", "EURCHF", "EUR", "CHF", "CROSS", 5, 0.00001, 0.0001, 0.00001, 1.12, 100000.0, 0.01, 100.0, 0.01, 0.96450, 2.2),
    SymbolSpec("GBPJPY", "GBPJPY", "GBP", "JPY", "CROSS", 3, 0.001, 0.01, 0.001, 0.66, 100000.0, 0.01, 100.0, 0.01, 192.030, 2.8),
    SymbolSpec("GBPCHF", "GBPCHF", "GBP", "CHF", "CROSS", 5, 0.00001, 0.0001, 0.00001, 1.12, 100000.0, 0.01, 100.0, 0.01, 1.12790, 2.8),
    SymbolSpec("AUDJPY", "AUDJPY", "AUD", "JPY", "CROSS", 3, 0.001, 0.01, 0.001, 0.66, 100000.0, 0.01, 100.0, 0.01, 99.000, 2.4),
    SymbolSpec("CADJPY", "CADJPY", "CAD", "JPY", "CROSS", 3, 0.001, 0.01, 0.001, 0.66, 100000.0, 0.01, 100.0, 0.01, 111.520, 2.5),
    SymbolSpec("CHFJPY", "CHFJPY", "CHF", "JPY", "CROSS", 3, 0.001, 0.01, 0.001, 0.66, 100000.0, 0.01, 100.0, 0.01, 170.250, 2.6),
    SymbolSpec("EURNZD", "EURNZD", "EUR", "NZD", "CROSS", 5, 0.00001, 0.0001, 0.00001, 0.60, 100000.0, 0.01, 100.0, 0.01, 1.80390, 3.2),
    SymbolSpec("GBPAUD", "GBPAUD", "GBP", "AUD", "CROSS", 5, 0.00001, 0.0001, 0.00001, 0.65, 100000.0, 0.01, 100.0, 0.01, 1.93970, 3.0),
    SymbolSpec("GBPCAD", "GBPCAD", "GBP", "CAD", "CROSS", 5, 0.00001, 0.0001, 0.00001, 0.74, 100000.0, 0.01, 100.0, 0.01, 1.72200, 3.0),
    SymbolSpec("AUDCAD", "AUDCAD", "AUD", "CAD", "CROSS", 5, 0.00001, 0.0001, 0.00001, 0.74, 100000.0, 0.01, 100.0, 0.01, 0.88770, 2.5),
    SymbolSpec("AUDNZD", "AUDNZD", "AUD", "NZD", "CROSS", 5, 0.00001, 0.0001, 0.00001, 0.60, 100000.0, 0.01, 100.0, 0.01, 1.08750, 2.6),
]

BROKER_SUFFIX_PATTERN = re.compile(r"^([A-Z]{6})(m|\.a|\.raw|\.pro|\.ecn|_i)?$")


class SymbolRegistry:
    """Manages canonical Forex symbols and their broker-specific aliases."""

    def __init__(self, broker_suffix: str = "") -> None:
        self._by_canonical: Dict[str, SymbolSpec] = {}
        self._broker_to_canonical: Dict[str, str] = {}
        self.broker_suffix = broker_suffix
        for spec in DEFAULT_FOREX_SYMBOLS:
            broker_sym = f"{spec.canonical_symbol}{broker_suffix}" if broker_suffix else spec.broker_symbol
            self.register(replace(spec, broker_symbol=broker_sym))

    def register(self, spec: SymbolSpec) -> None:
        canonical = spec.canonical_symbol.upper()
        self._by_canonical[canonical] = spec
        self._broker_to_canonical[spec.broker_symbol] = canonical
        # Pre-register common broker suffixes for seamless resolution
        for suffix in ("", "m", ".a", ".raw", ".pro", ".ecn"):
            self._broker_to_canonical[f"{canonical}{suffix}"] = canonical

    def map_broker_symbol(self, canonical_symbol: str, broker_symbol: str) -> SymbolSpec:
        canonical = canonical_symbol.upper()
        if canonical not in self._by_canonical:
            raise ValueError(f"Unknown canonical symbol: {canonical_symbol}")
        updated = replace(self._by_canonical[canonical], broker_symbol=broker_symbol)
        self._by_canonical[canonical] = updated
        self._broker_to_canonical[broker_symbol] = canonical
        return updated

    def resolve_canonical(self, symbol_or_broker: str) -> Optional[str]:
        if not symbol_or_broker:
            return None
        upper = symbol_or_broker.upper()
        if upper in self._by_canonical:
            return upper
        if symbol_or_broker in self._broker_to_canonical:
            return self._broker_to_canonical[symbol_or_broker]
        match = BROKER_SUFFIX_PATTERN.match(symbol_or_broker)
        if match and match.group(1) in self._by_canonical:
            return match.group(1)
        return None

    def get(self, symbol: str) -> SymbolSpec:
        canonical = self.resolve_canonical(symbol)
        if not canonical or canonical not in self._by_canonical:
            raise ValueError(f"Invalid or unsupported Forex symbol: {symbol}")
        spec = self._by_canonical[canonical]
        if not spec.enabled:
            raise ValueError(f"Symbol {canonical} is currently disabled")
        return spec

    def to_broker_symbol(self, canonical_symbol: str) -> str:
        return self.get(canonical_symbol).broker_symbol

    def list_all(self, enabled_only: bool = False) -> List[SymbolSpec]:
        specs = list(self._by_canonical.values())
        return [s for s in specs if s.enabled] if enabled_only else specs
