"""
Visualization Utilities
=======================

Generates a rich 3-panel dark-mode performance chart:
  Panel 1 : Intraday equity curve (MTM)
  Panel 2 : Drawdown percentage over time
  Panel 3 : Per-trade net PnL bar chart (green = win, red = loss)

Auto-opens the saved image on macOS via `open`.
"""

import os
import subprocess
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from typing import List, Tuple, Any

# ── Palette ──────────────────────────────────────────────────────────────────
BG_FIGURE  = "#0f172a"   # slate-950
BG_AXES    = "#1e293b"   # slate-800
FG_TEXT    = "#f8fafc"   # slate-50
FG_MUTED   = "#94a3b8"   # slate-400
GRID_COL   = "#334155"   # slate-700
GREEN      = "#22c55e"
RED        = "#ef4444"
INDIGO     = "#818cf8"
ORANGE     = "#fb923c"
# ─────────────────────────────────────────────────────────────────────────────


def _style_axes(ax, title: str):
    ax.set_facecolor(BG_AXES)
    ax.set_title(title, color=FG_TEXT, fontsize=11, fontweight="bold", pad=10)
    ax.tick_params(colors=FG_MUTED, labelsize=8)
    ax.grid(True, linestyle="--", linewidth=0.5, color=GRID_COL, alpha=0.7)
    for spine in ax.spines.values():
        spine.set_edgecolor(GRID_COL)


def plot_equity_curve(
    equity_curve: List[Tuple[str, float]],
    initial_capital: float,
    save_path: str,
    trades: list = None,
    summary: dict = None,
    auto_open: bool = True,
):
    """
    Generate and save a rich 3-panel dark-mode performance chart.

    :param equity_curve : List of (timestamp_str, equity_value) tuples.
    :param initial_capital : Starting capital in INR.
    :param save_path : Absolute or relative path for the output PNG.
    :param trades : Optional list of completed Trade objects for the PnL bar chart.
    :param summary : Optional summary dict for annotating key stats on the chart.
    :param auto_open : If True, call `open <file>` on macOS after saving.
    """
    if not equity_curve:
        print("No equity curve data — skipping plot.")
        return

    # ── Build equity DataFrame ────────────────────────────────────────────────
    df = pd.DataFrame(equity_curve, columns=["timestamp", "equity"])
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df.set_index("timestamp", inplace=True)

    df["peak"]   = df["equity"].cummax()
    df["dd_val"] = df["peak"] - df["equity"]
    df["dd_pct"] = (df["dd_val"] / df["peak"].clip(lower=1)) * 100.0

    max_dd_pct  = df["dd_pct"].max()
    final_pnl   = df["equity"].iloc[-1] - initial_capital

    # ── Figure layout ─────────────────────────────────────────────────────────
    has_trades = trades and len(trades) > 0
    nrows = 3 if has_trades else 2
    row_ratios = [3, 1, 1.5] if has_trades else [3, 1]

    fig = plt.figure(figsize=(14, 10 if has_trades else 8), facecolor=BG_FIGURE)
    gs  = fig.add_gridspec(nrows, 1, height_ratios=row_ratios, hspace=0.35)
    axes = [fig.add_subplot(gs[i]) for i in range(nrows)]

    # ── Panel 1 : Equity Curve ────────────────────────────────────────────────
    ax1 = axes[0]
    _style_axes(ax1, "Intraday Portfolio Equity (INR)")

    ax1.plot(df.index, df["equity"], color=INDIGO, linewidth=1.8, label="Portfolio Equity")
    ax1.axhline(initial_capital, color=FG_MUTED, linestyle="--", linewidth=1, alpha=0.6, label="Initial Capital")

    ax1.fill_between(df.index, initial_capital, df["equity"],
                     where=(df["equity"] >= initial_capital),
                     facecolor=GREEN, alpha=0.08)
    ax1.fill_between(df.index, initial_capital, df["equity"],
                     where=(df["equity"] < initial_capital),
                     facecolor=RED, alpha=0.08)

    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"₹{int(x):,}"))
    ax1.set_ylabel("Equity (INR)", color=FG_MUTED, fontsize=9)
    ax1.legend(facecolor=BG_FIGURE, edgecolor=GRID_COL, labelcolor=FG_TEXT, fontsize=8, loc="upper left")

    # Annotate final PnL in top-right corner
    pnl_color = GREEN if final_pnl >= 0 else RED
    pnl_text  = f"Net P&L: ₹{final_pnl:+,.2f}"
    ax1.annotate(pnl_text, xy=(0.99, 0.96), xycoords="axes fraction",
                 ha="right", va="top", fontsize=10, fontweight="bold",
                 color=pnl_color,
                 bbox=dict(boxstyle="round,pad=0.4", fc=BG_FIGURE, ec=GRID_COL, lw=1))

    # Annotate summary stats if provided
    if summary:
        stats = (
            f"Sharpe: {summary.get('sharpe_ratio', 0):.2f}  "
            f"WinRate: {summary.get('win_rate_pct', 0):.1f}%  "
            f"Trades: {summary.get('total_trades', 0)}  "
            f"Costs: ₹{summary.get('total_transaction_costs', 0):,.0f}"
        )
        ax1.annotate(stats, xy=(0.01, 0.04), xycoords="axes fraction",
                     ha="left", va="bottom", fontsize=8, color=FG_MUTED,
                     bbox=dict(boxstyle="round,pad=0.3", fc=BG_FIGURE, ec=GRID_COL, lw=0.8, alpha=0.8))

    # ── Panel 2 : Drawdown % ─────────────────────────────────────────────────
    ax2 = axes[1]
    _style_axes(ax2, "Drawdown (%)")

    ax2.fill_between(df.index, 0, -df["dd_pct"], facecolor=RED, alpha=0.35)
    ax2.plot(df.index, -df["dd_pct"], color="#f87171", linewidth=1.0)
    ax2.set_ylim(-max(max_dd_pct * 1.3, 0.5), 0.05)
    ax2.set_ylabel("DD %", color=FG_MUTED, fontsize=9)
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:.1f}%"))

    ax2.annotate(f"Max DD: {max_dd_pct:.2f}%",
                 xy=(0.99, 0.08), xycoords="axes fraction",
                 ha="right", va="bottom", fontsize=8, color=RED,
                 bbox=dict(boxstyle="round,pad=0.3", fc=BG_FIGURE, ec=GRID_COL, lw=0.8))

    # ── Panel 3 : Per-Trade PnL bar chart ────────────────────────────────────
    if has_trades:
        ax3 = axes[2]
        _style_axes(ax3, "Per-Trade Net P&L (INR)")

        pnl_values  = [t.net_pnl for t in trades]
        bar_colors  = [GREEN if v >= 0 else RED for v in pnl_values]
        trade_idx   = list(range(len(pnl_values)))

        ax3.bar(trade_idx, pnl_values, color=bar_colors, width=0.6, zorder=2)
        ax3.axhline(0, color=FG_MUTED, linewidth=0.8, linestyle="--", alpha=0.5)
        ax3.set_ylabel("Net PnL (INR)", color=FG_MUTED, fontsize=9)
        ax3.set_xlabel("Trade #", color=FG_MUTED, fontsize=9)
        ax3.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"₹{int(x):,}"))

        wins   = sum(1 for v in pnl_values if v >= 0)
        losses = len(pnl_values) - wins
        ax3.annotate(f"{wins}W / {losses}L",
                     xy=(0.99, 0.96), xycoords="axes fraction",
                     ha="right", va="top", fontsize=8, color=FG_MUTED,
                     bbox=dict(boxstyle="round,pad=0.3", fc=BG_FIGURE, ec=GRID_COL, lw=0.8))

    # ── X-axis formatting (shared) ────────────────────────────────────────────
    for ax in axes[:2]:
        ax.xaxis.set_major_formatter(
            matplotlib.dates.DateFormatter("%H:%M")
        )
        n_ticks = 10
        ax.xaxis.set_major_locator(matplotlib.dates.AutoDateLocator(maxticks=n_ticks))
        plt.setp(ax.xaxis.get_majorticklabels(), rotation=0)

    # ── Super title ───────────────────────────────────────────────────────────
    fig.suptitle("Backtest Performance Report", color=FG_TEXT,
                 fontsize=14, fontweight="bold", y=0.99)

    # ── Save ─────────────────────────────────────────────────────────────────
    plt.savefig(save_path, dpi=200, bbox_inches="tight", facecolor=BG_FIGURE)
    plt.close(fig)
    print(f"Chart saved → {os.path.abspath(save_path)}")

    # ── Auto-open on macOS ────────────────────────────────────────────────────
    if auto_open:
        try:
            subprocess.Popen(["open", os.path.abspath(save_path)])
        except Exception:
            pass  # silently skip on non-macOS
