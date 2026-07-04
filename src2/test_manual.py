"""
Manual Test Script for src2
===========================

Runs the LongStraddleStrategy backtest on NIFTY/BANKNIFTY options across a single date
or all dates, prints the performance report, and saves trades to a CSV.
"""

import os
import argparse
import pandas as pd
from datetime import datetime

from src2.runner import BacktestRunner
from src2.straddle_strategy import LongStraddleStrategy
from src2.data_feed import HistoricalDataFeed
from src2.visualizer import plot_equity_curve

def print_report(summary: dict):
    print("\n" + "="*50)
    print("        BACKTEST PERFORMANCE REPORT (src2)")
    print("="*50)
    print(f"Initial Capital          : INR {summary.get('initial_capital', 0.0):,.2f}")
    print(f"Final Equity             : INR {summary.get('final_equity', 0.0):,.2f}")
    print(f"Net PnL                  : INR {summary.get('net_pnl', 0.0):,.2f}")
    print(f"Return on Capital        : {summary.get('return_on_capital_pct', 0.0):.2f}%")
    print(f"Max Drawdown (Value)     : INR {summary.get('max_drawdown_value', 0.0):,.2f}")
    print(f"Max Drawdown (%)         : {summary.get('max_drawdown_pct', 0.0):.2f}%")
    print(f"Sharpe Ratio (Daily)     : {summary.get('sharpe_ratio', 0.0):.2f}")
    print(f"Sortino Ratio (Daily)    : {summary.get('sortino_ratio', 0.0):.2f}")
    print("-"*50)
    print(f"Total Completed Trades   : {summary.get('total_trades', 0)}")
    print(f"Winning Trades           : {summary.get('winning_trades', 0)}")
    print(f"Losing Trades            : {summary.get('losing_trades', 0)}")
    print(f"Win Rate                 : {summary.get('win_rate_pct', 0.0):.2f}%")
    print(f"Profit Factor            : {summary.get('profit_factor', 0.0):.2f}")
    print(f"Average PnL per Trade    : INR {summary.get('average_trade_pnl', 0.0):,.2f}")
    print(f"Max Win                  : INR {summary.get('max_win', 0.0):,.2f}")
    print(f"Max Loss                 : INR {summary.get('max_loss', 0.0):,.2f}")
    print(f"Total Transaction Costs  : INR {summary.get('total_transaction_costs', 0.0):,.2f}")
    print("="*50 + "\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NSE Straddle Backtest Runner")
    parser.add_argument("--date", type=str, default=None, help="Backtest for a specific YYYYMMDD date (runs all if omitted)")
    parser.add_argument("--symbol", type=str, default="NIFTY", help="Base symbol (e.g. NIFTY, BANKNIFTY)")
    parser.add_argument("--buffer", type=float, default=15.0, help="Whipsaw buffer in points (e.g. 15.0 for NIFTY, 50.0 for BANKNIFTY)")
    parser.add_argument("--plot", action="store_true", help="Generate and save an equity curve plot")
    parser.add_argument("--capital", type=float, default=1000000.0, help="Initial capital in INR")
    parser.add_argument("--snapshot", type=int, default=30, help="Intraday snapshot interval in minutes (only when running single date)")
    
    args = parser.parse_args()
    
    data_dir = "allData"
    temp_feed = HistoricalDataFeed(data_dir=data_dir, base_symbol=args.symbol)
    available_dates = temp_feed.loader.available_dates
    
    if args.date:
        if args.date not in available_dates:
            print(f"Error: Date {args.date} is not available in {data_dir}. Available dates are: {available_dates}")
            exit(1)
        test_dates = [args.date]
        print(f"Running simulation specifically for single date: {args.date}")
    else:
        test_dates = available_dates
        print(f"Running simulation for all {len(test_dates)} dates...")

    # Configure runner
    runner = BacktestRunner(
        base_symbol=args.symbol,
        initial_capital=args.capital,
        slippage_pct=0.0005,
        cost_model_type="nse",
        data_dir=data_dir
    )
    
    # Initialize strategy
    strategy = LongStraddleStrategy(whipsaw_buffer=args.buffer)
    
    # Execute backtest
    start_time = datetime.now()
    summary = runner.run(strategy, test_dates, snapshot_interval=args.snapshot)
    end_time = datetime.now()
    print(f"Backtest completed in {end_time - start_time}")
    
    # Print report
    print_report(summary)
    
    # Save trades to CSV
    trades = runner.engine.portfolio.completed_trades
    if trades:
        trade_dicts = []
        for t in trades:
            trade_dicts.append({
                "Instrument": t.instrument,
                "Direction": t.direction,
                "Qty (Lots)": t.quantity,
                "Entry Time": t.entry_timestamp,
                "Exit Time": t.exit_timestamp,
                "Entry Price": t.entry_price,
                "Exit Price": t.exit_price,
                "Gross PnL": t.gross_pnl,
                "Costs": t.cost,
                "Net PnL": t.net_pnl
            })
        trades_df = pd.DataFrame(trade_dicts)
        suffix = f"_{args.date}" if args.date else "_all"
        csv_filename = f"straddle_trades_{args.symbol.lower()}{suffix}.csv"
        trades_df.to_csv(csv_filename, index=False)
        print(f"Completed trades saved to {csv_filename} ({len(trades)} trades)")
    else:
        print("No trades executed.")

    # Save plot if requested
    if args.plot:
        suffix = f"_{args.date}" if args.date else "_all"
        plot_filename = f"equity_curve_{args.symbol.lower()}{suffix}.png"
        plot_equity_curve(runner.engine.equity_curve, args.capital, plot_filename)
        print(f"Equity curve plot saved to {plot_filename}")
