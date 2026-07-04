"""
Backtest Engine
===============

Design:
- Strategy code (not in this file) emits Order objects.
- BacktestEngine consumes orders, determines fill price/slippage,
  applies transaction costs, updates Portfolio, and logs trades.
- Portfolio is the single source of truth for positions and P&L,
  enforces risk constraints, and tracks completed round-trip trades.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional, List, Dict, Tuple, Any


# ---------------------------------------------------------------------------
# Order / Fill representation
# ---------------------------------------------------------------------------

class Side(Enum):
    BUY = "BUY"
    SELL = "SELL"


@dataclass
class Order:
    instrument: str
    side: Side
    quantity: int          # in lots
    timestamp: str          # e.g. "20221101 09:15:03"
    reason: str = ""        # "ENTRY", "ROLL_EXIT", "ROLL_ENTRY", "EOD_CLOSE"


@dataclass
class Fill:
    """What actually happened when an order was executed."""
    instrument: str
    side: Side
    quantity: int           # in lots
    requested_price: float
    fill_price: float       # after slippage
    timestamp: str
    reason: str
    cost: float = 0.0       # brokerage + other transaction costs


@dataclass
class Trade:
    """A closed round-trip trade matched via FIFO."""
    instrument: str
    direction: str          # "LONG" or "SHORT"
    quantity: int           # in lots
    entry_timestamp: str
    exit_timestamp: str
    entry_price: float
    exit_price: float
    gross_pnl: float
    cost: float
    net_pnl: float


# ---------------------------------------------------------------------------
# Portfolio: source of truth for positions and P&L
# ---------------------------------------------------------------------------

class PositionLimitError(Exception):
    pass


@dataclass
class PositionRecord:
    instrument: str
    quantity: int = 0          # signed: +1 long, -1 short, 0 flat
    avg_entry_price: float = 0.0
    realized_pnl: float = 0.0  # net realized pnl (net of costs)


class Portfolio:
    def __init__(self, lot_size: int, max_position: int = 1):
        self.lot_size = lot_size
        self.max_position = max_position
        self.positions: Dict[str, PositionRecord] = {}
        
        # Trade logs
        self.trade_log: List[Fill] = []
        self.completed_trades: List[Trade] = []
        
        # FIFO tracking: instrument -> list of dicts with keys: timestamp, qty (signed), price, cost
        self.open_entries: Dict[str, List[Dict[str, Any]]] = {}

    def _get_or_create(self, instrument: str) -> PositionRecord:
        if instrument not in self.positions:
            self.positions[instrument] = PositionRecord(instrument=instrument)
        return self.positions[instrument]

    def apply_fill(self, fill: Fill):
        pos = self._get_or_create(fill.instrument)
        signed_qty = fill.quantity if fill.side == Side.BUY else -fill.quantity
        new_qty = pos.quantity + signed_qty

        if abs(new_qty) > self.max_position:
            raise PositionLimitError(
                f"Order on {fill.instrument} would breach max position "
                f"({pos.quantity} -> {new_qty}, limit={self.max_position})"
            )

        instrument = fill.instrument
        if instrument not in self.open_entries:
            self.open_entries[instrument] = []

        remaining_qty = fill.quantity

        # Realize P&L when reducing/closing an existing position (opposite directions)
        if pos.quantity != 0 and (pos.quantity > 0) != (signed_qty > 0):
            while remaining_qty > 0 and self.open_entries[instrument]:
                entry = self.open_entries[instrument][0]
                entry_qty_abs = abs(entry['qty'])
                closed_qty = min(entry_qty_abs, remaining_qty)
                
                # Gross P&L calculation
                direction = "LONG" if entry['qty'] > 0 else "SHORT"
                if direction == "LONG":
                    gross_pnl = (fill.fill_price - entry['price']) * closed_qty * self.lot_size
                else:
                    gross_pnl = (entry['price'] - fill.fill_price) * closed_qty * self.lot_size

                # Apportion costs based on matched quantities
                entry_cost_share = entry['cost'] * (closed_qty / entry_qty_abs)
                exit_cost_share = fill.cost * (closed_qty / fill.quantity)
                total_trade_cost = entry_cost_share + exit_cost_share
                net_pnl = gross_pnl - total_trade_cost
                
                # Update realized net P&L on the position record
                pos.realized_pnl += net_pnl
                
                # Record completed Trade
                self.completed_trades.append(Trade(
                    instrument=instrument,
                    direction=direction,
                    quantity=closed_qty,
                    entry_timestamp=entry['timestamp'],
                    exit_timestamp=fill.timestamp,
                    entry_price=entry['price'],
                    exit_price=fill.fill_price,
                    gross_pnl=gross_pnl,
                    cost=total_trade_cost,
                    net_pnl=net_pnl
                ))

                # Deduct matched quantity from open entry
                remaining_qty -= closed_qty
                entry['qty'] = (entry_qty_abs - closed_qty) * (1 if entry['qty'] > 0 else -1)
                entry['cost'] -= entry_cost_share
                
                if entry['qty'] == 0:
                    self.open_entries[instrument].pop(0)

        # If there is remaining quantity, it opens/increases the position
        if remaining_qty > 0:
            cost_share = fill.cost * (remaining_qty / fill.quantity)
            self.open_entries[instrument].append({
                'timestamp': fill.timestamp,
                'qty': remaining_qty if fill.side == Side.BUY else -remaining_qty,
                'price': fill.fill_price,
                'cost': cost_share
            })

        # Recalculate average entry price for remaining position
        active_entries = self.open_entries[instrument]
        if active_entries:
            total_val = sum(abs(e['qty']) * e['price'] for e in active_entries)
            total_qty = sum(abs(e['qty']) for e in active_entries)
            pos.avg_entry_price = total_val / total_qty
        else:
            pos.avg_entry_price = 0.0

        pos.quantity = new_qty
        self.trade_log.append(fill)

    def unrealized_pnl(self, price_lookup: Dict[str, float]) -> float:
        """price_lookup: instrument -> current mark price"""
        total = 0.0
        for instrument, pos in self.positions.items():
            if pos.quantity != 0 and instrument in price_lookup:
                total += pos.quantity * (price_lookup[instrument] - pos.avg_entry_price) * self.lot_size
        return total

    def realized_pnl(self) -> float:
        return sum(pos.realized_pnl for pos in self.positions.values())

    def open_positions(self) -> Dict[str, int]:
        return {i: p.quantity for i, p in self.positions.items() if p.quantity != 0}


# ---------------------------------------------------------------------------
# Fill Models: Handles slippage and transaction cost logic
# ---------------------------------------------------------------------------

class FillModel:
    def __init__(self, slippage_pct: float = 0.0):
        self.slippage_pct = slippage_pct

    def get_fill(self, order: Order, quoted_price: float) -> Fill:
        raise NotImplementedError


class FlatFillModel(FillModel):
    """Simple fill model with constant flat brokerage."""
    def __init__(self, slippage_pct: float = 0.0, brokerage_per_order: float = 20.0):
        super().__init__(slippage_pct=slippage_pct)
        self.brokerage_per_order = brokerage_per_order

    def get_fill(self, order: Order, quoted_price: float) -> Fill:
        if order.side == Side.BUY:
            fill_price = quoted_price * (1 + self.slippage_pct)
        else:
            fill_price = quoted_price * (1 - self.slippage_pct)

        return Fill(
            instrument=order.instrument,
            side=order.side,
            quantity=order.quantity,
            requested_price=quoted_price,
            fill_price=fill_price,
            timestamp=order.timestamp,
            reason=order.reason,
            cost=self.brokerage_per_order,
        )


class NSEFillModel(FillModel):
    """Detailed transaction tax model for National Stock Exchange of India (NSE)."""
    def __init__(self, slippage_pct: float = 0.0, fallback_lot_size: int = 25):
        super().__init__(slippage_pct=slippage_pct)
        self.fallback_lot_size = fallback_lot_size

    def get_lot_size(self, instrument: str) -> int:
        """Helper to dynamically resolve lot size based on symbol patterns."""
        if "BANKNIFTY" in instrument:
            return 25
        elif "FINNIFTY" in instrument:
            return 40
        elif "MIDCPNIFTY" in instrument:
            return 75
        elif "NIFTY" in instrument:
            return 50
        return self.fallback_lot_size

    def calculate_transaction_costs(self, instrument: str, price: float, quantity: int, side: Side) -> float:
        lot_size = self.get_lot_size(instrument)
        turnover = price * quantity * lot_size
        
        if turnover == 0:
            return 0.0
            
        is_opt = instrument.endswith("CE") or instrument.endswith("PE")
        
        # 1. Brokerage: flat Rs 20 per order or 0.05% of turnover (whichever is lower)
        brokerage = min(20.0, turnover * 0.0005)
        
        # 2. STT (Securities Transaction Tax):
        # Futures: 0.0125% on Sell side only
        # Options: 0.0625% on Sell side only (on premium)
        stt = 0.0
        if side == Side.SELL:
            stt = turnover * (0.000625 if is_opt else 0.000125)
                
        # 3. Exchange Transaction Charge (NSE):
        # Futures: 0.0019%
        # Options: 0.053% (on premium)
        exch_charge = turnover * (0.00053 if is_opt else 0.000019)
            
        # 4. SEBI Turnover Fee: 0.0001% (Rs 10 per crore)
        sebi_fee = turnover * 0.000001
        
        # 5. Stamp Duty:
        # Futures: 0.002% on Buy side only
        # Options: 0.003% on Buy side only (on premium)
        stamp_duty = 0.0
        if side == Side.BUY:
            stamp_duty = turnover * (0.00003 if is_opt else 0.00002)
                
        # 6. GST: 18% on (Brokerage + Exchange Transaction Charges)
        gst = 0.18 * (brokerage + exch_charge)
        
        return brokerage + stt + exch_charge + sebi_fee + stamp_duty + gst

    def get_fill(self, order: Order, quoted_price: float) -> Fill:
        if order.side == Side.BUY:
            fill_price = quoted_price * (1 + self.slippage_pct)
        else:
            fill_price = quoted_price * (1 - self.slippage_pct)
            
        cost = self.calculate_transaction_costs(order.instrument, fill_price, order.quantity, order.side)
        
        return Fill(
            instrument=order.instrument,
            side=order.side,
            quantity=order.quantity,
            requested_price=quoted_price,
            fill_price=fill_price,
            timestamp=order.timestamp,
            reason=order.reason,
            cost=cost
        )


# ---------------------------------------------------------------------------
# Backtest Engine
# ---------------------------------------------------------------------------

class BacktestEngine:
    def __init__(self, initial_capital: float = 1000000.0, lot_size: int = 25,
                 max_position: int = 1, fill_model: Optional[FillModel] = None):
        self.initial_capital = initial_capital
        self.portfolio = Portfolio(lot_size=lot_size, max_position=max_position)
        self.fill_model = fill_model or FlatFillModel()
        self.equity_curve: List[Tuple[str, float]] = []  # (timestamp, total_equity)

    def process_order(self, order: Order, quoted_price: float) -> Fill:
        """
        Called by the driving loop for each order the strategy emits.
        quoted_price = current market price for order.instrument at order.timestamp
        """
        fill = self.fill_model.get_fill(order, quoted_price)
        self.portfolio.apply_fill(fill)
        return fill

    def record_equity(self, timestamp: str, price_lookup: Dict[str, float]):
        total = self.initial_capital + self.portfolio.realized_pnl() + self.portfolio.unrealized_pnl(price_lookup)
        self.equity_curve.append((timestamp, total))

    def summary(self) -> Dict[str, Any]:
        """
        Generate detailed statistics about the backtest run.
        """
        from src2.metrics import generate_performance_summary
        return generate_performance_summary(
            initial_capital=self.initial_capital,
            equity_curve=self.equity_curve,
            trades=self.portfolio.completed_trades,
            lot_size=self.portfolio.lot_size
        )