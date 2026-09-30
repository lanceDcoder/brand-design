"""Backtesting Engine (zero look-ahead), Walk-Forward Evaluator, and Performance Analytics."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from app.config import SignalDirection
from app.mt5.adapter import NormalizedCandle, NormalizedTick
from app.mt5.symbols import SymbolRegistry, SymbolSpec
from app.risk.engine import calculate_position_size
from app.strategies.base import BaseStrategy


def compute_performance_analytics(
    trades: List[Dict[str, Any]], initial_balance: float = 100000.0
) -> Dict[str, Any]:
    """
    Calculate institutional performance metrics across a list of completed trades.
    Never hides losing periods or fabricates performance.
    """
    total_trades = len(trades)
    if total_trades == 0:
        return {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "win_rate": 0.0,
            "gross_profit": 0.0,
            "gross_loss": 0.0,
            "net_profit": 0.0,
            "average_win": 0.0,
            "average_loss": 0.0,
            "largest_win": 0.0,
            "largest_loss": 0.0,
            "profit_factor": 0.0,
            "expectancy": 0.0,
            "average_trade": 0.0,
            "max_drawdown_pct": 0.0,
            "max_drawdown_usd": 0.0,
            "recovery_factor": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "average_holding_seconds": 0,
            "long_performance": {"trades": 0, "net_pnl": 0.0, "win_rate": 0.0},
            "short_performance": {"trades": 0, "net_pnl": 0.0, "win_rate": 0.0},
            "by_symbol": {},
            "by_strategy": {},
            "by_timeframe": {},
            "by_session": {},
        }

    pnls = [float(t.get("pnl", 0.0)) for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]

    gross_profit = round(sum(wins), 2)
    gross_loss = round(abs(sum(losses)), 2)
    net_profit = round(sum(pnls), 2)
    win_rate = round((len(wins) / total_trades) * 100.0, 2)
    avg_win = round(gross_profit / len(wins), 2) if wins else 0.0
    avg_loss = round(-gross_loss / len(losses), 2) if losses else 0.0
    largest_win = round(max(wins), 2) if wins else 0.0
    largest_loss = round(min(losses), 2) if losses else 0.0
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (99.9 if gross_profit > 0 else 0.0)
    avg_trade = round(net_profit / total_trades, 2)
    expectancy = avg_trade

    # Equity & Drawdown curve
    equity = initial_balance
    hwm = initial_balance
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    returns: List[float] = []

    for p in pnls:
        prev_eq = max(equity, 1.0)
        equity += p
        returns.append(p / prev_eq)
        if equity > hwm:
            hwm = equity
        dd_usd = hwm - equity
        dd_pct = (dd_usd / hwm * 100.0) if hwm > 0 else 0.0
        if dd_usd > max_dd_usd:
            max_dd_usd = dd_usd
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct

    recovery_factor = round(net_profit / max_dd_usd, 2) if max_dd_usd > 0 else 0.0

    # Sharpe & Sortino
    mean_ret = sum(returns) / len(returns)
    variance = sum((r - mean_ret) ** 2 for r in returns) / len(returns)
    std_ret = math.sqrt(variance)
    downside_var = sum((min(0.0, r)) ** 2 for r in returns) / len(returns)
    downside_std = math.sqrt(downside_var)

    sharpe = round((mean_ret / std_ret) * math.sqrt(252), 2) if std_ret > 1e-9 else 0.0
    sortino = round((mean_ret / downside_std) * math.sqrt(252), 2) if downside_std > 1e-9 else 0.0

    avg_holding = int(sum(int(t.get("duration", 0)) for t in trades) / total_trades)

    long_trades = [t for t in trades if str(t.get("direction", "BUY")).upper() == "BUY"]
    short_trades = [t for t in trades if str(t.get("direction", "BUY")).upper() == "SELL"]

    def _subset_stats(sub: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not sub:
            return {"trades": 0, "net_pnl": 0.0, "win_rate": 0.0}
        sub_pnls = [float(x.get("pnl", 0.0)) for x in sub]
        sub_wins = [p for p in sub_pnls if p > 0]
        return {
            "trades": len(sub),
            "net_pnl": round(sum(sub_pnls), 2),
            "win_rate": round(len(sub_wins) / len(sub) * 100.0, 2),
        }

    by_symbol: Dict[str, Dict[str, Any]] = {}
    by_strategy: Dict[str, Dict[str, Any]] = {}
    by_timeframe: Dict[str, Dict[str, Any]] = {}
    by_session: Dict[str, Dict[str, Any]] = {}

    for t in trades:
        sym = str(t.get("symbol", "EURUSD"))
        strat = str(t.get("strategy", "Unknown"))
        tf = str(t.get("timeframe", "H1"))
        sess = str(t.get("market_session", "LONDON"))
        by_symbol.setdefault(sym, []).append(t)  # type: ignore
        by_strategy.setdefault(strat, []).append(t)  # type: ignore
        by_timeframe.setdefault(tf, []).append(t)  # type: ignore
        by_session.setdefault(sess, []).append(t)  # type: ignore

    return {
        "total_trades": total_trades,
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": win_rate,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "net_profit": net_profit,
        "average_win": avg_win,
        "average_loss": avg_loss,
        "largest_win": largest_win,
        "largest_loss": largest_loss,
        "profit_factor": profit_factor,
        "expectancy": expectancy,
        "average_trade": avg_trade,
        "max_drawdown_pct": round(max_dd_pct, 2),
        "max_drawdown_usd": round(max_dd_usd, 2),
        "recovery_factor": recovery_factor,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "average_holding_seconds": avg_holding,
        "long_performance": _subset_stats(long_trades),
        "short_performance": _subset_stats(short_trades),
        "by_symbol": {k: _subset_stats(v) for k, v in by_symbol.items()},  # type: ignore
        "by_strategy": {k: _subset_stats(v) for k, v in by_strategy.items()},  # type: ignore
        "by_timeframe": {k: _subset_stats(v) for k, v in by_timeframe.items()},  # type: ignore
        "by_session": {k: _subset_stats(v) for k, v in by_session.items()},  # type: ignore
    }


@dataclass
class BacktestConfig:
    initial_balance: float = 100000.0
    risk_per_trade_pct: float = 0.5
    spread_pips: float = 1.2
    slippage_pips: float = 0.3
    commission_per_lot: float = 7.0
    swap_per_bar_per_lot: float = -0.15
    max_open_positions: int = 3
    max_drawdown_pct: float = 15.0


@dataclass
class BacktestReport:
    symbol: str
    timeframe: str
    strategy_name: str
    initial_balance: float
    final_balance: float
    equity_curve: List[Dict[str, Any]]
    drawdown_curve: List[Dict[str, Any]]
    trades: List[Dict[str, Any]]
    metrics: Dict[str, Any]
    monthly_performance: Dict[str, float] = field(default_factory=dict)
    walk_forward: Optional[Dict[str, Any]] = None


class BacktestEngine:
    """
    Event-driven candle-by-candle Backtesting Engine.
    Strictly prevents look-ahead bias: at step i, strategy only sees candles[:i+1].
    """

    def __init__(self, symbol_registry: Optional[SymbolRegistry] = None) -> None:
        self.symbols = symbol_registry or SymbolRegistry()

    def run(
        self,
        strategy: BaseStrategy,
        candles: List[NormalizedCandle],
        symbol: str,
        config: Optional[BacktestConfig] = None,
        walk_forward_split: bool = False,
    ) -> BacktestReport:
        cfg = config or BacktestConfig()
        spec: SymbolSpec = self.symbols.get(symbol)
        balance = cfg.initial_balance
        equity = cfg.initial_balance
        hwm = cfg.initial_balance

        open_positions: List[Dict[str, Any]] = []
        completed_trades: List[Dict[str, Any]] = []
        equity_curve: List[Dict[str, Any]] = []
        drawdown_curve: List[Dict[str, Any]] = []
        monthly_perf: Dict[str, float] = {}

        spread_price = cfg.spread_pips * spec.pip_size
        slippage_price = cfg.slippage_pips * spec.pip_size

        for i in range(len(candles)):
            bar = candles[i]
            # 1. Check SL/TP hits on existing open positions using current bar high/low
            still_open: List[Dict[str, Any]] = []
            for pos in open_positions:
                pos["bars_held"] = pos.get("bars_held", 0) + 1
                pos["swap"] = round(pos.get("swap", 0.0) + cfg.swap_per_bar_per_lot * pos["volume"], 2)
                closed_exit: Optional[float] = None
                exit_reason = ""

                if pos["side"] == "BUY":
                    if pos["stop_loss"] is not None and bar.low <= pos["stop_loss"]:
                        closed_exit = pos["stop_loss"] - slippage_price
                        exit_reason = "Stop Loss Hit"
                    elif pos["take_profit"] is not None and bar.high >= pos["take_profit"]:
                        closed_exit = pos["take_profit"]
                        exit_reason = "Take Profit Hit"
                else:
                    if pos["stop_loss"] is not None and bar.high >= pos["stop_loss"]:
                        closed_exit = pos["stop_loss"] + slippage_price
                        exit_reason = "Stop Loss Hit"
                    elif pos["take_profit"] is not None and bar.low <= pos["take_profit"]:
                        closed_exit = pos["take_profit"]
                        exit_reason = "Take Profit Hit"

                if closed_exit is not None:
                    diff = (closed_exit - pos["entry_price"]) if pos["side"] == "BUY" else (pos["entry_price"] - closed_exit)
                    gross = (diff / spec.tick_size) * spec.tick_value * pos["volume"]
                    net_pnl = round(gross - pos["commission"] + pos["swap"], 2)
                    balance = round(balance + net_pnl, 2)
                    month_key = bar.timestamp.strftime("%Y-%m")
                    monthly_perf[month_key] = round(monthly_perf.get(month_key, 0.0) + net_pnl, 2)
                    completed_trades.append({
                        "symbol": spec.canonical_symbol,
                        "strategy": strategy.name,
                        "timeframe": bar.timeframe,
                        "direction": pos["side"],
                        "entry": round(pos["entry_price"], spec.digits),
                        "exit": round(closed_exit, spec.digits),
                        "stop_loss": pos["stop_loss"],
                        "take_profit": pos["take_profit"],
                        "volume": pos["volume"],
                        "pnl": net_pnl,
                        "commission": pos["commission"],
                        "swap": pos["swap"],
                        "duration": pos["bars_held"] * 3600,
                        "reason": exit_reason,
                        "timestamp": bar.timestamp.isoformat(),
                        "bar_index": i,
                    })
                else:
                    diff = (bar.close - pos["entry_price"]) if pos["side"] == "BUY" else (pos["entry_price"] - bar.close)
                    pos["unrealized_pnl"] = round((diff / spec.tick_size) * spec.tick_value * pos["volume"], 2)
                    still_open.append(pos)

            open_positions = still_open
            unrealized = sum(p.get("unrealized_pnl", 0.0) for p in open_positions)
            equity = round(balance + unrealized, 2)
            if equity > hwm:
                hwm = equity
            dd_pct = round(((hwm - equity) / hwm * 100.0) if hwm > 0 else 0.0, 2)

            equity_curve.append({"timestamp": bar.timestamp.isoformat(), "equity": equity, "balance": balance})
            drawdown_curve.append({"timestamp": bar.timestamp.isoformat(), "drawdown_pct": dd_pct})

            # Stop opening new trades if max drawdown reached
            if dd_pct >= cfg.max_drawdown_pct:
                continue

            # 2. Evaluate strategy strictly on historical slice candles[:i+1] (NO LOOK-AHEAD)
            visible_slice = candles[: i + 1]
            sim_tick = NormalizedTick(
                canonical_symbol=spec.canonical_symbol,
                broker_symbol=spec.broker_symbol,
                bid=bar.close,
                ask=round(bar.close + spread_price, spec.digits),
                mid=round(bar.close + spread_price / 2.0, spec.digits),
                spread_price=spread_price,
                spread_pips=cfg.spread_pips,
                timestamp=bar.timestamp,
            )

            signal = strategy.evaluate(
                candles=visible_slice,
                tick=sim_tick,
                symbol_spec=spec,
                open_positions=open_positions,
                account_equity=equity,
            )

            if signal.direction == SignalDirection.EXIT and open_positions:
                for pos in open_positions:
                    exit_p = sim_tick.bid if pos["side"] == "BUY" else sim_tick.ask
                    diff = (exit_p - pos["entry_price"]) if pos["side"] == "BUY" else (pos["entry_price"] - exit_p)
                    gross = (diff / spec.tick_size) * spec.tick_value * pos["volume"]
                    net_pnl = round(gross - pos["commission"] + pos["swap"], 2)
                    balance = round(balance + net_pnl, 2)
                    completed_trades.append({
                        "symbol": spec.canonical_symbol,
                        "strategy": strategy.name,
                        "timeframe": bar.timeframe,
                        "direction": pos["side"],
                        "entry": round(pos["entry_price"], spec.digits),
                        "exit": round(exit_p, spec.digits),
                        "stop_loss": pos["stop_loss"],
                        "take_profit": pos["take_profit"],
                        "volume": pos["volume"],
                        "pnl": net_pnl,
                        "commission": pos["commission"],
                        "swap": pos["swap"],
                        "duration": pos.get("bars_held", 1) * 3600,
                        "reason": signal.reason,
                        "timestamp": bar.timestamp.isoformat(),
                        "bar_index": i,
                    })
                open_positions = []
                continue

            if signal.direction in (SignalDirection.BUY, SignalDirection.SELL) and len(open_positions) < cfg.max_open_positions:
                entry_p = (sim_tick.ask + slippage_price) if signal.direction == SignalDirection.BUY else (sim_tick.bid - slippage_price)
                sl_p = signal.stop_loss or (
                    entry_p - 20 * spec.pip_size if signal.direction == SignalDirection.BUY else entry_p + 20 * spec.pip_size
                )
                vol = calculate_position_size(
                    account_equity=equity,
                    risk_pct=cfg.risk_per_trade_pct,
                    entry_price=entry_p,
                    stop_loss_price=sl_p,
                    symbol_spec=spec,
                    volume_multiplier=signal.suggested_volume_multiplier,
                )
                if vol >= spec.min_volume:
                    open_positions.append({
                        "symbol": spec.canonical_symbol,
                        "side": signal.direction.value,
                        "volume": vol,
                        "entry_price": entry_p,
                        "stop_loss": sl_p,
                        "take_profit": signal.take_profit,
                        "commission": round(vol * cfg.commission_per_lot, 2),
                        "swap": 0.0,
                        "bars_held": 0,
                        "unrealized_pnl": 0.0,
                    })

        metrics = compute_performance_analytics(completed_trades, cfg.initial_balance)
        wf_data = None
        if walk_forward_split and len(candles) >= 30:
            n = len(candles)
            train_end = int(n * 0.6)
            val_end = int(n * 0.8)
            train_trades = [t for t in completed_trades if t.get("bar_index", 0) < train_end]
            val_trades = [t for t in completed_trades if train_end <= t.get("bar_index", 0) < val_end]
            oos_trades = [t for t in completed_trades if t.get("bar_index", 0) >= val_end]
            wf_data = {
                "training_period": compute_performance_analytics(train_trades, cfg.initial_balance),
                "validation_period": compute_performance_analytics(val_trades, cfg.initial_balance),
                "out_of_sample_period": compute_performance_analytics(oos_trades, cfg.initial_balance),
            }

        return BacktestReport(
            symbol=spec.canonical_symbol,
            timeframe=candles[0].timeframe if candles else "H1",
            strategy_name=strategy.name,
            initial_balance=cfg.initial_balance,
            final_balance=balance,
            equity_curve=equity_curve,
            drawdown_curve=drawdown_curve,
            trades=completed_trades,
            metrics=metrics,
            monthly_performance=monthly_perf,
            walk_forward=wf_data,
        )
