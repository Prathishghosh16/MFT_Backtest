# Usage Guide

All commands must be run from the project root (`mft/`).

---

## Desktop GUI

Launches the dark-mode Tkinter dashboard with embedded charts and a trade log.

```bash
PYTHONPATH=. python3 src2/gui_desktop.py
```

---

## CLI — Straddle Backtest (`src2/run.py`)

### Run a single date

```bash
PYTHONPATH=. python3 src2/run.py --index NIFTY --date 20221101
```

### Run all available dates

```bash
PYTHONPATH=. python3 src2/run.py --index NIFTY --date all
```

### Run with a custom whipsaw buffer

```bash
PYTHONPATH=. python3 src2/run.py --index BANKNIFTY --date 20221107 --buffer 50
```

### Run with custom capital

```bash
PYTHONPATH=. python3 src2/run.py --index NIFTY --date all --capital 500000
```

### Skip generating the performance chart

```bash
PYTHONPATH=. python3 src2/run.py --index NIFTY --date 20221101 --no-plot
```

### List all available trading dates

```bash
PYTHONPATH=. python3 src2/run.py --list-dates
```

---

## CLI Arguments Reference

| Argument | Short | Type | Default | Description |
|---|---|---|---|---|
| `--index` | `-i` | `str` | `NIFTY` | Index to trade: `NIFTY`, `BANKNIFTY`, or `FINNIFTY` |
| `--date` | `-d` | `str` | *(required)* | Date in `YYYYMMDD` format, or `all` for every available date |
| `--buffer` | `-b` | `float` | `15` (NIFTY/FINNIFTY), `50` (BANKNIFTY) | Whipsaw buffer in index points |
| `--capital` | `-c` | `float` | `1000000` | Initial capital in INR |
| `--list-dates` | `-l` | flag | — | Print all available dates and exit |
| `--no-plot` | — | flag | — | Skip saving the equity curve PNG |

---

## Default Lot Sizes

| Index | Lot Size |
|---|---|
| NIFTY | 50 |
| BANKNIFTY | 25 |
| FINNIFTY | 40 |

---

## Outputs

After a run completes, two files are saved in the project root:

| File | Description |
|---|---|
| `straddle_<index>_<date>.csv` | Trade-by-trade log (instrument, direction, qty, entry/exit time & price, PnL, costs) |
| `backtest_<index>_<date>.png` | Equity curve chart (auto-opens in Preview on macOS) |
