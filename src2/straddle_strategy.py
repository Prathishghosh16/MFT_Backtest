"""
Long Straddle Option Strategy
=============================

Strategy Rules:
1. Select the option instruments (CE & PE) expiring closest to the current date.
2. At every 1 second, check the strike closest to the futures price.
3. If no position is held, BUY 1 lot of CE and 1 lot of PE at that strike.
4. If a position is held and the futures price moves such that a different strike 
   is closer, SELL the old CE/PE and BUY 1 lot of the new CE/PE (rolling).
5. A 'whipsaw_buffer' is available to prevent excessive rolling on small price oscillations.
"""

import pandas as pd
from typing import Dict, Any, Optional

from src2.strategy import BaseStrategy

class LongStraddleStrategy(BaseStrategy):
    def __init__(self, whipsaw_buffer: float = 0.0):
        super().__init__()
        self.whipsaw_buffer = whipsaw_buffer
        
        # State tracking
        self.active_strike: Optional[int] = None
        self.ce_symbol: Optional[str] = None
        self.pe_symbol: Optional[str] = None

    def on_start(self):
        self.active_strike = None
        self.ce_symbol = None
        self.pe_symbol = None

    def on_update(self, timestamp_str: str, market_data: Dict[str, Any]):
        fut_price = market_data["futures_price"]
        expiry = market_data["expiry"]
        ts = market_data["timestamp"]
        
        # EOD reset logic (at 15:30:00, the runner will close positions)
        if ts.hour == 15 and ts.minute == 30:
            self.active_strike = None
            self.ce_symbol = None
            self.pe_symbol = None
            return

        # Find closest strike according to futures price
        closest_strike = self.data_feed.get_closest_strike(fut_price)
        
        if self.active_strike is None:
            # 1. First entry of the day
            self._enter_straddle(closest_strike, expiry, timestamp_str)
        else:
            # 2. Check if we need to roll to a new strike
            # Evaluate distance to active strike vs closest strike
            dist_active = abs(fut_price - self.active_strike)
            dist_closest = abs(fut_price - closest_strike)
            
            # Switch only if the new strike is closer than the active strike by more than the buffer
            if dist_active > dist_closest + self.whipsaw_buffer:
                # Roll exit
                self.sell(self.ce_symbol, 1, timestamp_str, "ROLL_EXIT")
                self.sell(self.pe_symbol, 1, timestamp_str, "ROLL_EXIT")
                
                # Roll entry
                self._enter_straddle(closest_strike, expiry, timestamp_str, reason="ROLL_ENTRY")

    def _enter_straddle(self, strike: int, expiry: str, timestamp_str: str, reason: str = "ENTRY"):
        self.active_strike = strike
        self.ce_symbol = f"{self.data_feed.base_symbol}{expiry}{strike}CE"
        self.pe_symbol = f"{self.data_feed.base_symbol}{expiry}{strike}PE"
        
        self.buy(self.ce_symbol, 1, timestamp_str, reason)
        self.buy(self.pe_symbol, 1, timestamp_str, reason)
