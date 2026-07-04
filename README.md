# NSE Options Straddle Backtesting Framework

A modular, event-driven backtesting engine written in Python to evaluate intraday options straddle strategies on historical NSE tick-level data (November 2022). It includes a realistic NSE transaction cost model, a second-by-second simulation loop, a FIFO P&L engine, and a dark-mode desktop GUI.

---

## 🛠️ Project Structure

```
mft/
├── src2/
│   ├── data_feed.py          # Tick ingestion, resampling, and lazy option loading
│   ├── engine.py             # Portfolio, fill models (Flat & NSE), backtest engine
│   ├── strategy.py           # BaseStrategy interface
│   ├── straddle_strategy.py  # Long Straddle with strike-rolling logic
│   ├── runner.py             # Second-by-second simulation loop & EOD close
│   ├── metrics.py            # Sharpe, Sortino, drawdown, win rate, profit factor
│   ├── visualizer.py         # 3-panel dark-mode equity chart (PNG)
│   ├── gui_desktop.py        # Tkinter desktop dashboard
│   └── test_manual.py        # Manual integration tests
├── allData/                  # Historical tick data (21 trading days, Nov 2022)
│   └── NSE_YYYYMMDD/
│       ├── Futures (Continuous)/   # NIFTY-I, BANKNIFTY-I, FINNIFTY-I (I/II/III)
│       └── Options/                # Per-contract CSVs (e.g., NIFTY221103017500CE.csv)
├── USAGE.md                  # CLI and GUI command reference
└── README.md                 # This file
```

---

## 💡 Key Architectural Decisions

### 1. Second-by-Second Event Loop
- **Decision**: The simulation ticks at **1-second** granularity from `09:15:00` to `15:30:00`.
- **Rationale**: Options strategies are highly sensitive to intraday price paths. A second-by-second loop catches rapid price movements, strike rolls, and stop-loss triggers that a bar-based loop would miss.

### 2. Lazy Option Loading (Memory Efficient)
- **Decision**: Option contract tick data is loaded **on-demand** the first time a symbol is referenced, then cached for the rest of that day.
- **Rationale**: A single day can contain hundreds of option contract files (gigabytes in total). Lazy loading means only the 2–4 contracts actually traded are ever read into memory.

### 3. FIFO Portfolio with Round-Trip Trade Matching
- **Decision**: The `Portfolio` class tracks open entries in a **FIFO queue** per instrument. When a position is closed, matched entry/exit pairs are recorded as completed `Trade` objects with apportioned costs.
- **Rationale**: FIFO is the standard accounting method for derivatives in India. Round-trip matching enables accurate per-trade P&L and reporting rather than only tracking net cash flow.

### 4. Realistic NSE Transaction Cost Model
- **Decision**: Every fill goes through `NSEFillModel`, which computes the full Indian regulatory fee stack for each order.
- **Rationale**: Transaction costs are a primary reason active retail strategies fail. Costs computed per order:

  | Component | Futures | Options |
  |---|---|---|
  | Brokerage | min(₹20, 0.05% of turnover) | min(₹20, 0.05% of turnover) |
  | STT | 0.0125% on sell side | 0.0625% on sell side |
  | Exchange Charge | 0.0019% | 0.053% |
  | GST | 18% on (brokerage + exchange) | 18% on (brokerage + exchange) |
  | SEBI Fee | 0.0001% | 0.0001% |
  | Stamp Duty | 0.002% on buy side | 0.003% on buy side |

### 5. Configurable Slippage
- **Decision**: Fill price is adjusted by a configurable `slippage_pct` (default **0.05%**) — added for buys, subtracted for sells.
- **Rationale**: Simulates bid-ask spread and execution latency. Without slippage, backtest results are overly optimistic.

### 6. Whipsaw Buffer for Strike Rolling
- **Decision**: The straddle strategy only rolls to a new strike when the new strike is closer than the current strike by more than `whipsaw_buffer` index points.
- **Rationale**: Without a buffer, the strategy would churn excessively on tiny price oscillations near the midpoint between two strikes, incurring unnecessary transaction costs.

---

## 📈 Strategy: Long Straddle with Strike Rolling

**File**: `src2/straddle_strategy.py`

### Logic
1. At market open (`09:15:00`), identify the **nearest expiry** weekly options for the chosen index.
2. Every second, find the strike **closest to the current futures price**.
3. If **no position** is held → **BUY** 1 lot of the ATM Call (CE) and Put (PE).
4. If a position is held and the futures price has drifted far enough that a **different strike** is now closer (by more than `whipsaw_buffer`) → **SELL** current CE/PE and **BUY** the new ATM CE/PE (roll).
5. At `15:30:00`, the runner **force-closes** any remaining open positions.

### Order Reasons Logged
| Reason | Meaning |
|---|---|
| `ENTRY` | Initial position opening at start of day |
| `ROLL_EXIT` | Closing old strike due to futures price movement |
| `ROLL_ENTRY` | Opening new strike after a roll |
| `EOD_CLOSE` | Automatic end-of-day liquidation by the runner |

### Default Lot Sizes
| Index | Lot Size |
|---|---|
| NIFTY | 50 |
| BANKNIFTY | 25 |
| FINNIFTY | 40 |

---

## 📊 Performance Metrics (`src2/metrics.py`)

After each run, the engine produces a summary with:

| Metric | Description |
|---|---|
| Net P&L | Final equity − initial capital |
| Return on Capital % | Net P&L as a percentage of initial capital |
| Max Drawdown (₹ & %) | Largest peak-to-trough decline |
| Sharpe Ratio | Annualised risk-adjusted return (252 trading days) |
| Sortino Ratio | Sharpe using only downside deviation |
| Win Rate % | % of trades with positive net P&L |
| Profit Factor | Gross profit ÷ gross loss |
| Avg Trade P&L | Mean net P&L per closed trade |
| Total Transaction Costs | Sum of all brokerage, taxes, and fees |

---

## 🖥️ Desktop GUI (`src2/gui_desktop.py`)

A dark-mode **Tkinter** dashboard with:
- Index and date selectors
- Embedded Matplotlib equity curve and drawdown chart
- Scrollable trade log grid (instrument, direction, qty, entry/exit time & price, net P&L)
- Whipsaw buffer and capital configuration

**Launch:**
```bash
PYTHONPATH=. python3 src2/gui_desktop.py
```

---

## 📈 Output Chart (`src2/visualizer.py`)

The CLI saves a **3-panel dark-mode PNG** chart:

| Panel | Content |
|---|---|
| 1 | Intraday portfolio equity curve (INR) with green/red fill above/below initial capital |
| 2 | Drawdown % over time |
| 3 | Per-trade net P&L bar chart (green = profit, red = loss) |

The chart auto-opens in Preview on macOS after saving.

---

## 🚀 Quick Start

### Install dependencies
```bash
pip install pandas numpy matplotlib
```

### Run the CLI backtester
```bash
# Single date
PYTHONPATH=. python3 src2/run.py --index NIFTY --date 20221101

# All available dates
PYTHONPATH=. python3 src2/run.py --index NIFTY --date all

# BANKNIFTY with custom buffer and capital
PYTHONPATH=. python3 src2/run.py --index BANKNIFTY --date 20221107 --buffer 50 --capital 500000

# List available dates
PYTHONPATH=. python3 src2/run.py --list-dates
```

See [`USAGE.md`](USAGE.md) for the full CLI reference.
