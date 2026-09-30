"""Strategy Registry exposing available strategies and their configuration schemas."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Type
from app.strategies.base import BaseStrategy
from app.strategies.implementations import (
    BreakoutStrategy,
    DCAStrategy,
    GridStrategy,
    MeanReversionStrategy,
    TrendFollowingStrategy,
)


class StrategyRegistry:
    def __init__(self) -> None:
        self._strategies: Dict[str, Type[BaseStrategy]] = {}
        for cls in (
            TrendFollowingStrategy,
            BreakoutStrategy,
            MeanReversionStrategy,
            GridStrategy,
            DCAStrategy,
        ):
            self.register(cls)

    def register(self, strategy_cls: Type[BaseStrategy]) -> None:
        self._strategies[strategy_cls.strategy_code.upper()] = strategy_cls
        self._strategies[strategy_cls.name.upper()] = strategy_cls

    def get_class(self, code_or_name: str) -> Type[BaseStrategy]:
        key = code_or_name.upper().strip()
        if key not in self._strategies:
            raise ValueError(f"Unknown strategy: {code_or_name}")
        return self._strategies[key]

    def instantiate(
        self, code_or_name: str, config: Optional[Dict[str, Any]] = None
    ) -> BaseStrategy:
        cls = self.get_class(code_or_name)
        return cls(config=config)

    def list_metadata(self) -> List[Dict[str, Any]]:
        seen = set()
        result: List[Dict[str, Any]] = []
        for cls in self._strategies.values():
            if cls.strategy_code in seen:
                continue
            seen.add(cls.strategy_code)
            result.append(
                {
                    "code": cls.strategy_code,
                    "name": cls.name,
                    "version": cls.version,
                    "default_config": cls.default_config(),
                    "schema": cls.config_schema(),
                }
            )
        return result


strategy_registry = StrategyRegistry()
