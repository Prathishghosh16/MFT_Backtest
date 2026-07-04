"""
Base Strategy Interface
=======================

All strategies should inherit from BaseStrategy. It provides standard helpers 
for submitting orders, retrieving active position sizes, and standard lifecycle hooks.
"""

from typing import List, Dict, Optional, Any
from src2.engine import Order, Side, Portfolio

class BaseStrategy:
    def __init__(self):
        self.portfolio: Optional[Portfolio] = None
        self._order_buffer: List[Order] = []

    def set_portfolio(self, portfolio: Portfolio):
        """Associates the active portfolio with the strategy to query position details."""
        self.portfolio = portfolio

    def submit_order(self, order: Order):
        """Manually buffer an Order object for execution."""
        self._order_buffer.append(order)

    def buy(self, instrument: str, quantity: int, timestamp: str, reason: str = ""):
        """Helper method to submit a BUY order."""
        self.submit_order(Order(
            instrument=instrument,
            side=Side.BUY,
            quantity=quantity,
            timestamp=timestamp,
            reason=reason
        ))

    def sell(self, instrument: str, quantity: int, timestamp: str, reason: str = ""):
        """Helper method to submit a SELL order."""
        self.submit_order(Order(
            instrument=instrument,
            side=Side.SELL,
            quantity=quantity,
            timestamp=timestamp,
            reason=reason
        ))

    def get_position(self, instrument: str) -> int:
        """Retrieve current signed position size (+ for long, - for short, 0 for flat)."""
        if self.portfolio is None:
            return 0
        return self.portfolio.open_positions().get(instrument, 0)

    def on_start(self):
        """Lifecycle hook called before the backtest begins."""
        pass

    def on_update(self, timestamp: str, market_data: Dict[str, Any]):
        """
        Lifecycle hook called at every time step of the simulation.
        
        :param timestamp: The current step timestamp string (e.g. YYYY-MM-DD HH:MM:SS)
        :param market_data: A dictionary containing available price data/bars at this timestamp.
        """
        pass

    def on_end(self):
        """Lifecycle hook called after the backtest completes."""
        pass

    def _retrieve_orders(self) -> List[Order]:
        """Called by the runner to fetch and clear buffered orders."""
        orders = self._order_buffer
        self._order_buffer = []
        return orders
