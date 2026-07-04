"""
Straddle Backtest CLI
=====================

Usage examples:
  Run NIFTY for 2022-11-01:
      PYTHONPATH=. python3 src2/run.py --index NIFTY --date 20221101

  Run BANKNIFTY with custom buffer:
      PYTHONPATH=. python3 src2/run.py --index BANKNIFTY --date 20221107 --buffer 50

  Run all available dates:
      PYTHONPATH=. python3 src2/run.py --index NIFTY --date all

  List available dates:
      PYTHONPATH=. python3 src2/run.py --list-dates
"""

import argparse
import os
import sys
from datetime import datetime

import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src2.runner import BacktestRunner
from src2.straddle_strategy import LongStraddleStrategy
from src2.data_feed import HistoricalDataFeed
from src2.visualizer import plot_equity_curve

# ── Sensible defaults per index ───────────────────────────────────────────────
BUFFER_DEFAULTS = {"NIFTY": 15.0, "BANKNIFTY": 50.0, "FINNIFTY": 15.0}
LOT_SIZES       = {"NIFTY": 50,   "BANKNIFTY": 25,   "FINNIFTY": 40}

# ── Helpers ───────────────────────────────────────────────────────────────────
def fmt_inr(val: float) -> str:
    return f"₹{val:+,.2f}" if val >= 0 else f"₹{val:,.2f}"

def print_header(index: str, date_label: str, buffer: float):
    print("\n" + "─" * 55)
    print(f"  STRADDLE BACKTEST  |  {index}  |  {date_label}")
    print(f"  Whipsaw Buffer : {buffer} pts")
    print("─" * 55)

def print_report(summary: dict):
    pnl = summary.get("net_pnl", 0.0)
    pnl_sign = "+" if pnl >= 0 else ""
    ret_pct   = summary.get("return_on_capital_pct", 0.0)
    
    print(f"\n  Return            {pnl_sign}{ret_pct:.2f}%   ({fmt_inr(pnl)})")
    print(f"  Max Drawdown      {summary.get('max_drawdown_pct', 0):.2f}%   ({fmt_inr(-summary.get('max_drawdown_value', 0))})")
    print(f"  Sharpe / Sortino  {summary.get('sharpe_ratio', 0):.2f}  /  {summary.get('sortino_ratio', 0):.2f}")
    print()
    print(f"  Total Trades      {summary.get('total_trades', 0)}")
    print(f"  Win Rate          {summary.get('win_rate_pct', 0):.1f}%  ({summary.get('winning_trades', 0)}W / {summary.get('losing_trades', 0)}L)")
    print(f"  Profit Factor     {summary.get('profit_factor', 0):.2f}")
    print(f"  Avg Trade PnL     {fmt_inr(summary.get('average_trade_pnl', 0))}")
    print(f"  Gross Profit      {fmt_inr(summary.get('gross_profit', 0))}")
    print(f"  Gross Loss        {fmt_inr(-summary.get('gross_loss', 0))}")
    print(f"  Transaction Costs {fmt_inr(-summary.get('total_transaction_costs', 0))}")
    print("─" * 55 + "\n")

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        prog="run.py",
        description="Intraday Options Straddle Backtester",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )

    parser.add_argument(
        "--index", "-i",
        choices=["NIFTY", "BANKNIFTY", "FINNIFTY"],
        default="NIFTY",
        metavar="INDEX",
        help="Index to trade: NIFTY | BANKNIFTY | FINNIFTY  (default: NIFTY)"
    )
    parser.add_argument(
        "--date", "-d",
        default=None,
        metavar="YYYYMMDD|all",
        help="Trading date in YYYYMMDD format, or 'all' to run every available date"
    )
    parser.add_argument(
        "--buffer", "-b",
        type=float,
        default=None,
        metavar="POINTS",
        help="Whipsaw buffer in index points (default: 15 for NIFTY/FINNIFTY, 50 for BANKNIFTY)"
    )
    parser.add_argument(
        "--capital", "-c",
        type=float,
        default=1_000_000.0,
        metavar="INR",
        help="Initial capital in INR  (default: 1,000,000)"
    )
    parser.add_argument(
        "--list-dates", "-l",
        action="store_true",
        help="List all available trading dates and exit"
    )
    parser.add_argument(
        "--no-plot",
        action="store_true",
        help="Skip generating the performance chart"
    )

    args = parser.parse_args()

    # ── Discover dates ────────────────────────────────────────────────────────
    feed = HistoricalDataFeed(data_dir="allData", base_symbol=args.index)
    available = feed.loader.available_dates

    if args.list_dates:
        print(f"\nAvailable dates for {args.index} ({len(available)} days):\n")
        for d in available:
            print(f"  {d[:4]}-{d[4:6]}-{d[6:8]}")
        print()
        sys.exit(0)

    if not args.date:
        parser.error("--date is required. Use --list-dates to see available dates, or pass 'all'.")

    # ── Resolve date list ─────────────────────────────────────────────────────
    if args.date.lower() == "all":
        dates = available
        date_label = f"ALL {len(dates)} days"
    else:
        if args.date not in available:
            sys.exit(
                f"\nDate {args.date} not found in allData.\n"
                f"Run with --list-dates to see what's available.\n"
            )
        dates = [args.date]
        date_label = f"{args.date[:4]}-{args.date[4:6]}-{args.date[6:8]}"

    # ── Resolve buffer ────────────────────────────────────────────────────────
    buffer = args.buffer if args.buffer is not None else BUFFER_DEFAULTS[args.index]

    # ── Run simulation ────────────────────────────────────────────────────────
    print_header(args.index, date_label, buffer)
    print(f"  Running simulation…")
    t0 = datetime.now()

    runner = BacktestRunner(
        base_symbol=args.index,
        initial_capital=args.capital,
        slippage_pct=0.0005,
        cost_model_type="nse",
        data_dir="allData"
    )
    strategy = LongStraddleStrategy(whipsaw_buffer=buffer)
    
    # Snapshots only when simulating a single day
    snap = 30 if len(dates) == 1 else 0
    summary = runner.run(strategy, dates, snapshot_interval=snap)

    elapsed = (datetime.now() - t0).total_seconds()
    print(f"  Done in {elapsed:.1f}s")

    # ── Print metrics ─────────────────────────────────────────────────────────
    print_report(summary)

    # ── Save trades CSV ───────────────────────────────────────────────────────
    trades = runner.engine.portfolio.completed_trades
    if trades:
        suffix = args.date if args.date.lower() != "all" else "all"
        csv_path = f"straddle_{args.index.lower()}_{suffix}.csv"
        rows = [{
            "Instrument":  t.instrument,
            "Direction":   t.direction,
            "Qty":         t.quantity,
            "Entry Time":  t.entry_timestamp,
            "Exit Time":   t.exit_timestamp,
            "Entry Price": round(t.entry_price, 4),
            "Exit Price":  round(t.exit_price, 4),
            "Gross PnL":   round(t.gross_pnl, 4),
            "Costs":       round(t.cost, 4),
            "Net PnL":     round(t.net_pnl, 4),
        } for t in trades]
        pd.DataFrame(rows).to_csv(csv_path, index=False)
        print(f"  Trades log  → {os.path.abspath(csv_path)}")

    # ── Generate & auto-open plot ─────────────────────────────────────────────
    if not args.no_plot:
        suffix = args.date if args.date.lower() != "all" else "all"
        png_path = f"backtest_{args.index.lower()}_{suffix}.png"
        plot_equity_curve(
            equity_curve=runner.engine.equity_curve,
            initial_capital=args.capital,
            save_path=png_path,
            trades=trades,
            summary=summary,
            auto_open=True,     # opens the image in Preview on macOS
        )

if __name__ == "__main__":
    main()
