"""
Grid Trading Strategy for Deriv CALL/PUT contracts.

Strategy Logic:
- Define grid levels above and below an anchor price
- When price drops to a level below → buy CALL (expect bounce up)
- When price rises to a level above → buy PUT (expect bounce down)
- Each contract has fixed duration (ticks)
- Track triggered levels to prevent duplicates within a cooldown

Correction #1: Exact, testable rules defined here.
"""
import logging
import time
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class GridLevel:
    """A single grid level with state tracking."""
    offset: int  # Negative = below anchor, Positive = above anchor
    price: float  # Calculated trigger price
    direction: str  # CALL (below) or PUT (above)
    
    # Trigger state
    last_triggered_at: Optional[float] = None  # epoch timestamp
    is_on_cooldown: bool = False
    
    # Statistics
    total_triggers: int = 0
    wins: int = 0
    losses: int = 0


@dataclass
class GridState:
    """Complete grid state for a symbol."""
    symbol: str
    anchor_price: float
    levels: List[GridLevel] = field(default_factory=list)
    cooldown_seconds: float = 30.0  # Min time between triggers on same level
    created_at: float = field(default_factory=lambda: time.time())


class GridStrategy:
    """
    Grid trading strategy for Deriv fixed-duration CALL/PUT contracts.
    
    Entry Rules:
    - Price crosses below a grid level → generate CALL signal
    - Price crosses above a grid level → generate PUT signal
    - Each level has a cooldown to prevent rapid re-triggers
    
    Exit Rules:
    - Contracts expire naturally (fixed duration in ticks)
    - No manual exit (Deriv contracts settle automatically)
    
    Sizing:
    - Fixed stake per contract (configurable)
    - All risk checks must pass before execution
    """
    
    def __init__(self, symbol: str, anchor_price: float,
                 levels_per_side: int = None, spacing_pips: float = None,
                 stake: float = None, duration_ticks: int = None):
        
        self.symbol = symbol
        self.anchor_price = anchor_price
        self.levels_per_side = levels_per_side or settings.GRID_LEVELS_PER_SIDE
        self.spacing_pips = spacing_pips or settings.GRID_SPACING_PIPS
        self.stake = stake or settings.GRID_DEFAULT_STAKE
        self.duration_ticks = duration_ticks or settings.GRID_CONTRACT_DURATION
        
        self.grid = self._build_grid()
        self._current_price = anchor_price
        self._signal_counter = 0
        
        logger.info(
            f"Grid initialized: symbol={symbol}, anchor={anchor_price}, "
            f"levels={self.levels_per_side}x2, spacing={self.spacing_pips} pips, "
            f"stake={self.stake}, duration={self.duration_ticks}t"
        )
    
    def _build_grid(self) -> GridState:
        """Build grid levels above and below anchor price."""
        grid = GridState(
            symbol=self.symbol,
            anchor_price=self.anchor_price
        )
        
        # Calculate pip value for this symbol
        # Deriv synthetic indices: 1 pip = 0.01 for most R_XXX indices
        pip_value = self._get_pip_value(self.symbol)
        price_step = self.spacing_pips * pip_value
        
        # Levels BELOW anchor → CALL direction
        for i in range(1, self.levels_per_side + 1):
            level = GridLevel(
                offset=-i,
                price=self.anchor_price - (i * price_step),
                direction="CALL"
            )
            grid.levels.append(level)
        
        # Levels ABOVE anchor → PUT direction
        for i in range(1, self.levels_per_side + 1):
            level = GridLevel(
                offset=i,
                price=self.anchor_price + (i * price_step),
                direction="PUT"
            )
            grid.levels.append(level)
        
        return grid
    
    def _get_pip_value(self, symbol: str) -> float:
        """Get pip value for a symbol. Deriv synthetics use 0.01."""
        if symbol.startswith("R_"):
            return 0.01  # Standard for Volatility indices
        return 0.01  # Default
    
    def on_tick(self, tick: Dict) -> Optional[Dict]:
        """
        Process a new tick and check for grid level crossings.
        
        Returns a signal dict if a grid level is triggered, None otherwise.
        
        Signal format:
        {
            "signal_id": str,
            "symbol": str,
            "contract_type": "CALL" | "PUT",
            "stake": float,
            "duration": int,
            "grid_level": int,
            "trigger_price": float,
            "current_price": float
        }
        """
        quote = tick.get("quote")
        epoch = tick.get("epoch", time.time())
        
        if quote is None:
            return None
        
        prev_price = self._current_price
        self._current_price = quote
        
        # Check each grid level for crossing
        for level in self.grid.levels:
            if self._is_level_triggered(level, prev_price, quote, epoch):
                signal = self._generate_signal(level, quote, epoch)
                if signal:
                    return signal
        
        return None
    
    def _is_level_triggered(self, level: GridLevel, prev_price: float,
                           current_price: float, epoch: float) -> bool:
        """
        Check if a grid level was crossed by the latest tick.
        
        Uses price crossing logic:
        - CALL level (below): prev_price >= level.price > current_price
        - PUT level (above): prev_price <= level.price < current_price
        
        Also checks cooldown.
        """
        # Cooldown check
        if level.last_triggered_at:
            elapsed = epoch - level.last_triggered_at
            if elapsed < self.grid.cooldown_seconds:
                return False
        
        trigger_price = level.price
        
        if level.direction == "CALL":
            # Price dropped through the level
            return prev_price >= trigger_price > current_price
        elif level.direction == "PUT":
            # Price rose through the level
            return prev_price <= trigger_price < current_price
        
        return False
    
    def _generate_signal(self, level: GridLevel, current_price: float,
                        epoch: float) -> Optional[Dict]:
        """Generate a trading signal from a triggered grid level."""
        # Update level state
        level.last_triggered_at = epoch
        level.total_triggers += 1
        
        # Generate unique signal ID
        self._signal_counter += 1
        signal_id = f"grid-{self.symbol}-{int(epoch)}-{self._signal_counter}"
        
        signal = {
            "signal_id": signal_id,
            "symbol": self.symbol,
            "contract_type": level.direction,
            "stake": self.stake,
            "duration": self.duration_ticks,
            "grid_level": level.offset,
            "trigger_price": level.price,
            "current_price": current_price,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        logger.info(
            f"Grid signal: {level.direction} at level {level.offset} "
            f"(price={level.price:.5f}), current={current_price:.5f}"
        )
        
        return signal
    
    def record_outcome(self, grid_level: int, won: bool):
        """Record trade outcome for a grid level's statistics."""
        for level in self.grid.levels:
            if level.offset == grid_level:
                if won:
                    level.wins += 1
                else:
                    level.losses += 1
                break
    
    def update_anchor(self, new_price: float):
        """
        Recenter the grid at a new anchor price.
        Used when price moves far from original anchor.
        """
        old_anchor = self.anchor_price
        self.anchor_price = new_price
        self.grid.anchor_price = new_price
        self.grid = self._build_grid()
        
        logger.info(f"Grid recentered: {old_anchor:.5f} → {new_price:.5f}")
    
    def should_recenter(self, current_price: float, threshold_pct: float = 20.0) -> bool:
        """Check if price has moved far enough to warrant recentering."""
        if self.anchor_price == 0:
            return False
        deviation_pct = abs(current_price - self.anchor_price) / self.anchor_price * 100
        return deviation_pct > threshold_pct
    
    def get_status(self) -> Dict:
        """Get current grid status for dashboard display."""
        total_triggers = sum(l.total_triggers for l in self.grid.levels)
        total_wins = sum(l.wins for l in self.grid.levels)
        total_losses = sum(l.losses for l in self.grid.levels)
        
        levels_data = []
        for level in self.grid.levels:
            on_cooldown = False
            if level.last_triggered_at:
                elapsed = time.time() - level.last_triggered_at
                on_cooldown = elapsed < self.grid.cooldown_seconds
            
            levels_data.append({
                "offset": level.offset,
                "price": level.price,
                "direction": level.direction,
                "last_triggered": level.last_triggered_at,
                "on_cooldown": on_cooldown,
                "triggers": level.total_triggers,
                "wins": level.wins,
                "losses": level.losses
            })
        
        return {
            "symbol": self.symbol,
            "anchor_price": self.anchor_price,
            "current_price": self._current_price,
            "levels_per_side": self.levels_per_side,
            "spacing_pips": self.spacing_pips,
            "stake": self.stake,
            "duration_ticks": self.duration_ticks,
            "total_triggers": total_triggers,
            "total_wins": total_wins,
            "total_losses": total_losses,
            "win_rate": (total_wins / total_triggers * 100 if total_triggers > 0 else 0),
            "levels": sorted(levels_data, key=lambda x: x["offset"]),
            "deviation_from_anchor": self._current_price - self.anchor_price
        }
