"""
Performance Metrics Calculator
=============================

Computes standard backtest statistics including:
- Win rate, profit factor, gross profit/loss, average trade P&L
- Equity-based metrics: Sharpe ratio, Sortino ratio, Max Drawdown (value and %)
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Tuple, Any
from dataclasses import asdict

def calculate_drawdowns(equity_curve: List[Tuple[Any, float]]) -> Tuple[float, float, List[float]]:
    """
    Calculate maximum drawdown and maximum drawdown percentage from an equity curve.
    equity_curve: List of (timestamp, equity_value)
    Returns: (max_dd_val, max_dd_pct, dd_pct_list)
    """
    if not equity_curve:
        return 0.0, 0.0, []

    equities = np.array([e[1] for e in equity_curve])
    peaks = np.maximum.accumulate(equities)
    
    # Avoid division by zero if peaks are <= 0
    safe_peaks = np.where(peaks <= 0, 1.0, peaks)
    
    dd_vals = peaks - equities
    dd_pcts = dd_vals / safe_peaks
    
    return float(np.max(dd_vals)), float(np.max(dd_pcts)), list(dd_pcts)

def calculate_sharpe_ratio(daily_returns: pd.Series, risk_free_rate: float = 0.0, annualization_factor: float = 252.0) -> float:
    """
    Calculate the Sharpe ratio.
    """
    if daily_returns.empty or daily_returns.std() == 0:
        return 0.0
    mean_ret = daily_returns.mean()
    std_ret = daily_returns.std()
    return float((mean_ret - risk_free_rate / annualization_factor) / std_ret * np.sqrt(annualization_factor))

def calculate_sortino_ratio(daily_returns: pd.Series, risk_free_rate: float = 0.0, annualization_factor: float = 252.0) -> float:
    """
    Calculate the Sortino ratio (using downside deviation).
    """
    if daily_returns.empty:
        return 0.0
    
    mean_ret = daily_returns.mean()
    downside_returns = daily_returns[daily_returns < 0]
    
    if downside_returns.empty or downside_returns.std() == 0:
        return 0.0
        
    # Standard deviation of negative returns
    downside_std = downside_returns.std()
    return float((mean_ret - risk_free_rate / annualization_factor) / downside_std * np.sqrt(annualization_factor))

def generate_performance_summary(
    initial_capital: float,
    equity_curve: List[Tuple[Any, float]],
    trades: List[Any],
    lot_size: int
) -> Dict[str, Any]:
    """
    Generate a comprehensive performance summary dictionary.
    
    :param initial_capital: Starting capital.
    :param equity_curve: List of (timestamp, equity) tuples.
    :param trades: List of Trade objects.
    :param lot_size: Lot size used in calculations.
    """
    if not equity_curve:
        return {"error": "No equity curve data available."}
        
    final_equity = equity_curve[-1][1]
    net_pnl = final_equity - initial_capital
    
    # 1. Drawdowns
    max_dd_val, max_dd_pct, _ = calculate_drawdowns(equity_curve)
    
    # 2. Daily / Period Returns for Sharpe & Sortino
    # We aggregate the equity curve by day if the timestamps contain date info
    df_eq = pd.DataFrame(equity_curve, columns=['timestamp', 'equity'])
    df_eq['date'] = pd.to_datetime(df_eq['timestamp']).dt.date
    
    # Take the last equity value of each day
    daily_equity = df_eq.groupby('date')['equity'].last()
    daily_returns = daily_equity.pct_change().dropna()
    
    sharpe = calculate_sharpe_ratio(daily_returns)
    sortino = calculate_sortino_ratio(daily_returns)
    
    # 3. Trade Metrics
    num_trades = len(trades)
    winning_trades = [t for t in trades if t.net_pnl > 0]
    losing_trades = [t for t in trades if t.net_pnl <= 0]
    
    num_wins = len(winning_trades)
    num_losses = len(losing_trades)
    win_rate = num_wins / num_trades if num_trades > 0 else 0.0
    
    gross_profit = sum(t.net_pnl for t in winning_trades)
    gross_loss = sum(abs(t.net_pnl) for t in losing_trades)
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (float('inf') if gross_profit > 0 else 1.0)
    
    avg_pnl = sum(t.net_pnl for t in trades) / num_trades if num_trades > 0 else 0.0
    total_costs = sum(t.cost for t in trades)
    
    max_win = max([t.net_pnl for t in trades]) if num_trades > 0 else 0.0
    max_loss = min([t.net_pnl for t in trades]) if num_trades > 0 else 0.0
    
    return {
        "initial_capital": initial_capital,
        "final_equity": final_equity,
        "net_pnl": net_pnl,
        "return_on_capital_pct": (net_pnl / initial_capital) * 100.0,
        "max_drawdown_value": max_dd_val,
        "max_drawdown_pct": max_dd_pct * 100.0,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "total_trades": num_trades,
        "winning_trades": num_wins,
        "losing_trades": num_losses,
        "win_rate_pct": win_rate * 100.0,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "profit_factor": profit_factor,
        "average_trade_pnl": avg_pnl,
        "max_win": max_win,
        "max_loss": max_loss,
        "total_transaction_costs": total_costs
    }
