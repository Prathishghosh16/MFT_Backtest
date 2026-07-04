"""
Backtest Runner
===============

The main driver that coordinates the HistoricalDataFeed, BaseStrategy, and BacktestEngine.
Executes the simulation step-by-step (second-by-second) and handles end-of-day closures.
"""

import pandas as pd
from typing import List, Dict, Any, Optional
import logging

from src2.engine import BacktestEngine, Order, Side, FlatFillModel, NSEFillModel
from src2.data_feed import HistoricalDataFeed
from src2.strategy import BaseStrategy

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class BacktestRunner:
    def __init__(
        self,
        base_symbol: str = "NIFTY",
        initial_capital: float = 1000000.0,
        slippage_pct: float = 0.0005,
        cost_model_type: str = "nse",  # "nse" or "flat"
        lot_size: Optional[int] = None,
        max_position: int = 1,
        data_dir: str = "allData"
    ):
        self.base_symbol = base_symbol
        self.initial_capital = initial_capital
        
        # Determine fallback lot size if not specified
        if lot_size is None:
            if base_symbol == "BANKNIFTY":
                lot_size = 25
            elif base_symbol == "FINNIFTY":
                lot_size = 40
            else:
                lot_size = 50  # NIFTY default

        # Configure Fill Cost Model
        if cost_model_type.lower() == "nse":
            fill_model = NSEFillModel(slippage_pct=slippage_pct, fallback_lot_size=lot_size)
        else:
            fill_model = FlatFillModel(slippage_pct=slippage_pct)

        self.engine = BacktestEngine(
            initial_capital=initial_capital,
            lot_size=lot_size,
            max_position=max_position,
            fill_model=fill_model
        )
        
        self.data_feed = HistoricalDataFeed(data_dir=data_dir, base_symbol=base_symbol)

    def run(self, strategy: BaseStrategy, dates: List[str], snapshot_interval: int = 0) -> Dict[str, Any]:
        """
        Run the backtest for the specified strategy across a list of dates.
        """
        strategy.set_portfolio(self.engine.portfolio)
        # Inject the data feed into the strategy so it can look up prices
        strategy.data_feed = self.data_feed

        strategy.on_start()

        is_single_date = len(dates) == 1

        for date_str in dates:
            logging.info(f"Processing date: {date_str}")
            try:
                self.data_feed.setup_day(date_str)
            except Exception as e:
                logging.error(f"Failed to setup day {date_str}: {e}. Skipping day.")
                continue

            # Event loop: Step second-by-second
            timeline = self.data_feed.timeline
            for ts in timeline:
                ts_str = ts.strftime("%Y-%m-%d %H:%M:%S")
                
                # Get current futures price
                fut_price = self.data_feed.get_futures_price(ts)
                
                # Pack market data context for this step
                market_data = {
                    "futures_price": fut_price,
                    "expiry": self.data_feed.nearest_expiry,
                    "timestamp": ts
                }
                
                # 1. Update Strategy
                strategy.on_update(ts_str, market_data)
                
                # 2. Process any emitted orders
                orders = strategy._retrieve_orders()
                for order in orders:
                    quoted_price = self._resolve_price(order.instrument, ts)
                    if quoted_price is None:
                        logging.warning(
                            f"Skipping order on {order.instrument} at {ts_str}: price unavailable."
                        )
                        continue
                    
                    self.engine.process_order(order, quoted_price)

                # 3. Handle Day End Auto-Exit (at 15:30:00, ensure portfolio is flat)
                if ts == timeline[-1]:
                    self._force_close_positions(ts)

                # 4. Record Equity MTM
                price_lookup = self._build_price_lookup(ts)
                self.engine.record_equity(ts_str, price_lookup)

                # 5. Optional Intraday Snapshot for Single Date Analysis
                if is_single_date and snapshot_interval > 0:
                    if ts.second == 0 and ts.minute % snapshot_interval == 0:
                        realized_pnl = self.engine.portfolio.realized_pnl()
                        unrealized_pnl = self.engine.portfolio.unrealized_pnl(price_lookup)
                        total_equity = self.initial_capital + realized_pnl + unrealized_pnl
                        active_strike_str = str(strategy.active_strike) if hasattr(strategy, 'active_strike') and strategy.active_strike is not None else "None"
                        pos_str = ", ".join(f"{inst}:{qty}" for inst, qty in self.engine.portfolio.open_positions().items()) or "FLAT"
                        logging.info(
                            f"Snapshot {ts.strftime('%H:%M:%S')} | Futures: {fut_price:.1f} | Active Strike: {active_strike_str} | "
                            f"Positions: [{pos_str}] | Realized PnL: INR {realized_pnl:+.2f} | "
                            f"Unrealized PnL: INR {unrealized_pnl:+.2f} | Equity: INR {total_equity:,.2f}"
                        )

        strategy.on_end()
        return self.engine.summary()

    def _resolve_price(self, instrument: str, ts: pd.Timestamp) -> Optional[float]:
        """Look up price of instrument (future or option) at timestamp."""
        if instrument.endswith("-I") or instrument.endswith("-II") or instrument.endswith("-III"):
            return self.data_feed.get_futures_price(ts)
        else:
            return self.data_feed.get_option_price(instrument, ts)

    def _build_price_lookup(self, ts: pd.Timestamp) -> Dict[str, float]:
        """Build price dictionary for currently held positions at timestamp."""
        open_positions = self.engine.portfolio.open_positions()
        price_lookup = {}
        for inst in open_positions:
            price = self._resolve_price(inst, ts)
            if price is not None:
                price_lookup[inst] = price
        return price_lookup

    def _force_close_positions(self, ts: pd.Timestamp):
        """Liquidates all outstanding positions at the final close prices."""
        open_positions = self.engine.portfolio.open_positions()
        ts_str = ts.strftime("%Y-%m-%d %H:%M:%S")
        
        for inst, qty in list(open_positions.items()):
            if qty == 0:
                continue
                
            side = Side.SELL if qty > 0 else Side.BUY
            order = Order(
                instrument=inst,
                side=side,
                quantity=abs(qty),
                timestamp=ts_str,
                reason="EOD_CLOSE"
            )
            
            quoted_price = self._resolve_price(inst, ts)
            if quoted_price is not None:
                self.engine.process_order(order, quoted_price)
                logging.info(f"EOD Auto-Close: {side.value} {abs(qty)} lots of {inst} at {quoted_price}")
            else:
                logging.error(f"EOD Auto-Close Failed: No price for {inst} at {ts_str}")
