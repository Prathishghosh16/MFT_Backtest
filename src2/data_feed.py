"""
Historical Data Feed
====================

Manages loading, resampling, and alignment of tick data from the allData directory.
Implements lazy-loading of options data to optimize memory usage and execution speed.
"""

import os
import glob
import pandas as pd
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple


class DataLoader:
    """
    Scans the allData directory, parses tick CSVs, and provides helpers
    for loading futures and options data. Ported from the old src package.
    """

    def __init__(self, data_dir: str = "allData"):
        self.data_dir = data_dir
        self.available_dates = self._get_available_dates()

    def _get_available_dates(self) -> List[str]:
        """Scan data_dir for NSE_YYYYMMDD folders and return sorted date strings."""
        pattern = os.path.join(self.data_dir, "NSE_*")
        dirs = glob.glob(pattern)
        dates = []
        for d in dirs:
            folder_name = os.path.basename(d)
            parts = folder_name.split('_')
            if len(parts) == 2 and parts[1].isdigit():
                dates.append(parts[1])
        return sorted(dates)

    def load_futures_ticks(self, date_str: str, symbol: str = "BANKNIFTY-I") -> pd.DataFrame:
        """
        Load tick data for a futures contract on a specific date.
        Returns a DataFrame with columns ['Date','Time','Price','Volume','OpenInterest']
        and a Datetime index.
        """
        file_path = os.path.join(
            self.data_dir, f"NSE_{date_str}", "Futures (Continuous)", f"{symbol}.csv"
        )
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Data file not found: {file_path}")

        df = pd.read_csv(file_path, names=['Date', 'Time', 'Price', 'Volume', 'OpenInterest'])
        df['Datetime'] = pd.to_datetime(df['Date'].astype(str) + ' ' + df['Time'])
        df.set_index('Datetime', inplace=True)
        return df

    def load_options_ticks(self, date_str: str, option_symbol: str) -> pd.DataFrame:
        """
        Load tick data for an options contract on a specific date.
        option_symbol is the filename without .csv, e.g. 'BANKNIFTY22110341000CE'.
        """
        file_path = os.path.join(
            self.data_dir, f"NSE_{date_str}", "Options", f"{option_symbol}.csv"
        )
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Data file not found: {file_path}")

        df = pd.read_csv(file_path, names=['Date', 'Time', 'Price', 'Volume', 'OpenInterest'])
        df['Datetime'] = pd.to_datetime(df['Date'].astype(str) + ' ' + df['Time'])
        df.set_index('Datetime', inplace=True)
        return df

    def get_available_options(self, date_str: str) -> List[str]:
        """Return a sorted list of all option symbol names available for a given date."""
        options_dir = os.path.join(self.data_dir, f"NSE_{date_str}", "Options")
        if not os.path.exists(options_dir):
            return []
        files = glob.glob(os.path.join(options_dir, "*.csv"))
        return sorted([os.path.basename(f).replace(".csv", "") for f in files])

class HistoricalDataFeed:
    def __init__(self, data_dir: str = "allData", base_symbol: str = "NIFTY"):
        self.data_dir = data_dir
        self.base_symbol = base_symbol
        self.loader = DataLoader(data_dir=data_dir)
        
        # Current active day state
        self.current_date_str: Optional[str] = None
        self.nearest_expiry: Optional[str] = None
        self.timeline: List[pd.Timestamp] = []
        
        # Caches
        self.futures_series: Optional[pd.Series] = None
        self.option_cache: Dict[str, pd.Series] = {}
        self.available_options: List[str] = []
        self.available_strikes: List[int] = []

    def find_nearest_expiry(self, date_str: str) -> Optional[str]:
        """Find the nearest expiry YYMMDD option string for the date_str."""
        available = self.loader.get_available_options(date_str)
        if not available:
            return None
            
        expiries: Set[str] = set()
        prefix_len = len(self.base_symbol)
        for opt in available:
            if opt.startswith(self.base_symbol):
                # Extract YYMMDD (6 chars after prefix)
                expiry_str = opt[prefix_len:prefix_len+6]
                if expiry_str.isdigit():
                    expiries.add(expiry_str)
                    
        if not expiries:
            return None
            
        current_date = datetime.strptime(date_str, "%Y%m%d").date()
        valid_expiries = []
        for exp in expiries:
            try:
                exp_date = datetime.strptime("20" + exp, "%Y%m%d").date()
                if exp_date >= current_date:
                    valid_expiries.append((exp_date, exp))
            except ValueError:
                continue
                
        if not valid_expiries:
            return None
            
        # Return the earliest valid expiry date
        valid_expiries.sort()
        return valid_expiries[0][1]

    def setup_day(self, date_str: str):
        """Prepare the data feed for a new trading day."""
        self.current_date_str = date_str
        self.nearest_expiry = self.find_nearest_expiry(date_str)
        self.option_cache.clear()
        
        if not self.nearest_expiry:
            raise ValueError(f"No option expiry found for date {date_str} and symbol {self.base_symbol}")

        # 1. Load continuous futures data
        fut_symbol = f"{self.base_symbol}-I"
        fut_ticks = self.loader.load_futures_ticks(date_str, fut_symbol)
        
        # Resample to 1-second last price
        self.futures_series = fut_ticks['Price'].resample('1S').last().ffill()
        
        # 2. Define the timeline (9:15:00 to 15:30:00)
        start_time = pd.to_datetime(f"{date_str} 09:15:00")
        end_time = pd.to_datetime(f"{date_str} 15:30:00")
        
        # Generate the second-by-second schedule
        self.timeline = pd.date_range(start=start_time, end=end_time, freq='1S').tolist()
        
        # Forward-fill futures price across the timeline range
        self.futures_series = self.futures_series.reindex(self.timeline).ffill()
        
        # 3. Cache list of options and parse strikes for the nearest expiry
        prefix = f"{self.base_symbol}{self.nearest_expiry}"
        self.available_options = [
            opt for opt in self.loader.get_available_options(date_str)
            if opt.startswith(prefix)
        ]
        
        strikes = set()
        prefix_len = len(prefix)
        for opt in self.available_options:
            strike_str = opt[prefix_len:-2]
            if strike_str.isdigit():
                strikes.add(int(strike_str))
        self.available_strikes = sorted(list(strikes))

    def get_futures_price(self, timestamp: pd.Timestamp) -> float:
        """Get underlying futures price at timestamp."""
        if self.futures_series is None:
            raise ValueError("Data feed not initialized for the day. Call setup_day first.")
        return float(self.futures_series.loc[timestamp])

    def get_option_price(self, option_symbol: str, timestamp: pd.Timestamp) -> Optional[float]:
        """Get option price at timestamp, lazy-loading and caching option data if necessary."""
        if option_symbol not in self.option_cache:
            # On-demand lazy load
            try:
                opt_ticks = self.loader.load_options_ticks(self.current_date_str, option_symbol)
                # Resample option prices to 1-second frequency
                series = opt_ticks['Price'].resample('1S').last().ffill()
                # Reindex to full day timeline and ffill to handle lack of ticks
                series = series.reindex(self.timeline).ffill()
                self.option_cache[option_symbol] = series
            except Exception:
                # Return None if the file is missing or cannot be loaded
                return None
                
        series = self.option_cache[option_symbol]
        price = series.loc[timestamp]
        if pd.isna(price):
            return None
        return float(price)

    def get_closest_strike(self, futures_price: float) -> int:
        """Find the strike closest to the futures price."""
        if not self.available_strikes:
            raise ValueError("No strikes available.")
        # Find index of closest strike
        closest = min(self.available_strikes, key=lambda k: abs(futures_price - k))
        return closest
