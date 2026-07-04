"""
Native Desktop GUI
==================

A dark-mode Tkinter application with embedded Matplotlib charts and 
scrollable trade log grids for local desktop backtesting.
"""

import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox
import pandas as pd
from datetime import datetime

import matplotlib
import matplotlib.dates as mdates
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

# Ensure parent directory is in search path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src2.runner import BacktestRunner
from src2.straddle_strategy import LongStraddleStrategy
from src2.data_feed import HistoricalDataFeed

# Styling Constants
BG_DARK = "#0f172a"      # slate-900
BG_CARD = "#1e293b"      # slate-800
FG_LIGHT = "#f8fafc"     # slate-50
FG_MUTED = "#94a3b8"     # slate-400
ACCENT = "#6366f1"       # indigo-500
ACCENT_GREEN = "#2ecc71"
ACCENT_RED = "#e74c3c"
FONT_FAMILY = "Helvetica"

class StraddleGUIApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Options Straddle Backtest Dashboard")
        self.root.geometry("1200x850")
        self.root.configure(bg=BG_DARK)
        
        # Load available dates
        self.data_feed = HistoricalDataFeed(data_dir="allData", base_symbol="NIFTY")
        self.available_dates = self.data_feed.loader.available_dates
        
        self.setup_styles()
        self.create_layout()
        
        # Initial populate
        self.date_combo['values'] = self.available_dates
        if self.available_dates:
            self.date_combo.current(0)

    def setup_styles(self):
        self.style = ttk.Style()
        self.style.theme_use("clam")
        
        # Configure overall themes
        self.style.configure(".", background=BG_DARK, foreground=FG_LIGHT, font=(FONT_FAMILY, 10))
        
        # Cards
        self.style.configure("Card.TFrame", background=BG_CARD, borderwidth=1, relief="flat")
        
        # Buttons
        self.style.configure("Accent.TButton", 
                             background=ACCENT, 
                             foreground=FG_LIGHT, 
                             font=(FONT_FAMILY, 10, "bold"), 
                             borderwidth=0, 
                             focusthickness=0)
        self.style.map("Accent.TButton", 
                       background=[("active", "#4f46e5"), ("pressed", "#4338ca")])
        
        # Labels
        self.style.configure("TLabel", background=BG_DARK, foreground=FG_LIGHT)
        self.style.configure("Card.TLabel", background=BG_CARD, foreground=FG_LIGHT)
        self.style.configure("Title.TLabel", background=BG_DARK, font=(FONT_FAMILY, 14, "bold"), foreground=FG_LIGHT)
        self.style.configure("Section.TLabel", background=BG_CARD, font=(FONT_FAMILY, 11, "bold"), foreground=FG_LIGHT)
        
        # Inputs
        self.style.configure("TCombobox", fieldbackground=BG_DARK, background=BG_CARD, foreground=FG_LIGHT, bordercolor=FG_MUTED)
        self.style.configure("TEntry", fieldbackground=BG_DARK, foreground=FG_LIGHT, bordercolor=FG_MUTED)
        
        # Treeview (Trade Log table)
        self.style.configure("Treeview", 
                             background=BG_CARD, 
                             fieldbackground=BG_CARD, 
                             foreground=FG_LIGHT, 
                             rowheight=25, 
                             gridcolor="#334155")
        self.style.configure("Treeview.Heading", 
                             background="#0f172a", 
                             foreground=FG_LIGHT, 
                             font=(FONT_FAMILY, 9, "bold"))
        self.style.map("Treeview", 
                       background=[("selected", "#334155")], 
                       foreground=[("selected", FG_LIGHT)])

    def create_layout(self):
        # Master grid layout
        self.root.columnconfigure(0, weight=1)
        self.root.columnconfigure(1, weight=3)
        self.root.rowconfigure(0, weight=1)
        
        # ----------------------------------------------------
        # Left Panel (Controls)
        # ----------------------------------------------------
        left_panel = ttk.Frame(self.root, padding=20)
        left_panel.grid(row=0, column=0, sticky="nsew")
        left_panel.columnconfigure(0, weight=1)
        
        # Title
        title_lbl = ttk.Label(left_panel, text="Straddle Backtester", style="Title.TLabel")
        title_lbl.grid(row=0, column=0, sticky="w", pady=(0, 2))
        subtitle_lbl = ttk.Label(left_panel, text="Intraday Options Desktop GUI", font=(FONT_FAMILY, 9), foreground=FG_MUTED)
        subtitle_lbl.grid(row=1, column=0, sticky="w", pady=(0, 20))
        
        # Card container for settings
        settings_card = ttk.Frame(left_panel, style="Card.TFrame", padding=15)
        settings_card.grid(row=2, column=0, sticky="nsew", pady=10)
        settings_card.columnconfigure(0, weight=1)
        
        ttk.Label(settings_card, text="Simulation Settings", style="Section.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 15))
        
        # Symbol Selection
        ttk.Label(settings_card, text="Symbol", font=(FONT_FAMILY, 9), foreground=FG_MUTED, style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(5, 2))
        self.symbol_combo = ttk.Combobox(settings_card, values=["NIFTY", "BANKNIFTY", "FINNIFTY"], state="readonly")
        self.symbol_combo.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        self.symbol_combo.current(0)
        self.symbol_combo.bind("<<ComboboxSelected>>", self.on_symbol_change)
        
        # Date Selection
        ttk.Label(settings_card, text="Date", font=(FONT_FAMILY, 9), foreground=FG_MUTED, style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=(5, 2))
        self.date_combo = ttk.Combobox(settings_card, state="readonly")
        self.date_combo.grid(row=4, column=0, sticky="ew", pady=(0, 10))
        
        # Initial Capital
        ttk.Label(settings_card, text="Initial Capital (INR)", font=(FONT_FAMILY, 9), foreground=FG_MUTED, style="Card.TLabel").grid(row=5, column=0, sticky="w", pady=(5, 2))
        self.capital_ent = ttk.Entry(settings_card)
        self.capital_ent.insert(0, "1000000")
        self.capital_ent.grid(row=6, column=0, sticky="ew", pady=(0, 10))
        
        # Whipsaw Buffer
        ttk.Label(settings_card, text="Whipsaw Buffer (pts)", font=(FONT_FAMILY, 9), foreground=FG_MUTED, style="Card.TLabel").grid(row=7, column=0, sticky="w", pady=(5, 2))
        self.buffer_ent = ttk.Entry(settings_card)
        self.buffer_ent.insert(0, "15.0")
        self.buffer_ent.grid(row=8, column=0, sticky="ew", pady=(0, 20))
        
        # Run Button
        self.run_btn = ttk.Button(settings_card, text="Run Simulation", style="Accent.TButton", command=self.run_backtest)
        self.run_btn.grid(row=9, column=0, sticky="ew", ipady=8)
        
        # ----------------------------------------------------
        # Right Panel (Dashboard Results)
        # ----------------------------------------------------
        right_panel = ttk.Frame(self.root, padding=20)
        right_panel.grid(row=0, column=1, sticky="nsew")
        right_panel.columnconfigure(0, weight=1)
        right_panel.rowconfigure(1, weight=1) # chart takes maximum space
        
        # 1. Metrics Grid
        metrics_frame = ttk.Frame(right_panel)
        metrics_frame.grid(row=0, column=0, sticky="ew", pady=(0, 15))
        for i in range(4):
            metrics_frame.columnconfigure(i, weight=1)
            
        self.metric_cards = {}
        metric_titles = ["Return & Net P&L", "Sharpe & Sortino", "Max Drawdown", "Trades & Win Rate"]
        for i, title in enumerate(metric_titles):
            f = ttk.Frame(metrics_frame, style="Card.TFrame", padding=10)
            f.grid(row=0, column=i, padx=5, sticky="nsew")
            f.columnconfigure(0, weight=1)
            
            ttk.Label(f, text=title, font=(FONT_FAMILY, 9, "bold"), foreground=FG_MUTED, style="Card.TLabel").grid(row=0, column=0, sticky="w")
            
            val_lbl = ttk.Label(f, text="--", font=(FONT_FAMILY, 15, "bold"), style="Card.TLabel")
            val_lbl.grid(row=1, column=0, sticky="w", pady=(5, 2))
            
            sub_lbl = ttk.Label(f, text="--", font=(FONT_FAMILY, 8), foreground=FG_MUTED, style="Card.TLabel")
            sub_lbl.grid(row=2, column=0, sticky="w")
            
            self.metric_cards[title] = (val_lbl, sub_lbl)
            
        # 2. Matplotlib Chart Frame (2-row: equity on top, drawdown below)
        self.chart_frame = ttk.Frame(right_panel, style="Card.TFrame", padding=10)
        self.chart_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 15))
        self.chart_frame.rowconfigure(0, weight=1)
        self.chart_frame.columnconfigure(0, weight=1)

        self.fig = Figure(figsize=(8, 5), facecolor=BG_DARK)
        gs = self.fig.add_gridspec(2, 1, height_ratios=[3, 1], hspace=0.35)
        self.ax   = self.fig.add_subplot(gs[0])   # equity
        self.ax_dd = self.fig.add_subplot(gs[1], sharex=self.ax)  # drawdown

        for ax in (self.ax, self.ax_dd):
            ax.set_facecolor(BG_CARD)
            ax.tick_params(colors=FG_MUTED, labelsize=7)
            ax.grid(True, linestyle="--", alpha=0.3, color="#334155")
            for sp in ax.spines.values():
                sp.set_edgecolor("#334155")

        self.ax.set_title("Intraday Equity Curve", color=FG_LIGHT, fontsize=10, fontweight="bold")
        self.ax_dd.set_title("Drawdown (%)", color=FG_LIGHT, fontsize=9, fontweight="bold")

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.chart_frame)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")
        
        # 3. Trade Table Log Frame
        table_frame = ttk.Frame(right_panel, style="Card.TFrame", padding=10)
        table_frame.grid(row=2, column=0, sticky="ew")
        table_frame.columnconfigure(0, weight=1)
        
        ttk.Label(table_frame, text="Trades Log", style="Section.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 5))
        
        # Scrollable Treeview
        columns = ("Instrument", "Direction", "Qty", "Entry Time", "Exit Time", "Entry Price", "Exit Price", "Net PnL")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=8)
        self.tree.grid(row=1, column=0, sticky="nsew")
        
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=110, anchor="center")
            
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

    def on_symbol_change(self, event):
        sym = self.symbol_combo.get()
        # Set buffer defaults
        self.buffer_ent.delete(0, tk.END)
        if sym == "BANKNIFTY":
            self.buffer_ent.insert(0, "50.0")
        else:
            self.buffer_ent.insert(0, "15.0")

    def run_backtest(self):
        symbol = self.symbol_combo.get()
        date_str = self.date_combo.get()
        
        if not date_str:
            messagebox.showerror("Error", "No trading date selected.")
            return
            
        try:
            capital = float(self.capital_ent.get())
            buffer = float(self.buffer_ent.get())
        except ValueError:
            messagebox.showerror("Error", "Capital and Buffer must be numeric values.")
            return

        self.run_btn.configure(state="disabled")
        self.root.update()
        
        try:
            # 1. Initialize Runner & Strategy
            runner = BacktestRunner(
                base_symbol=symbol,
                initial_capital=capital,
                slippage_pct=0.0005,
                cost_model_type="nse",
                data_dir="allData"
            )
            strategy = LongStraddleStrategy(whipsaw_buffer=buffer)
            
            # 2. Run simulation
            summary = runner.run(strategy, [date_str], snapshot_interval=0)
            trades = runner.engine.portfolio.completed_trades
            equity_curve = runner.engine.equity_curve
            
            # 3. Update Metrics Dashboard
            self.update_metrics_labels(summary)
            
            # 4. Draw Chart
            self.update_chart(equity_curve, capital)
            
            # 5. Populate Trades Grid
            self.update_trades_table(trades)
            
        except Exception as e:
            messagebox.showerror("Simulation Error", f"Failed to execute backtest: {e}")
        finally:
            self.run_btn.configure(state="normal")

    def update_metrics_labels(self, summary: dict):
        pnl = summary.get("net_pnl", 0.0)
        ret_pct = summary.get("return_on_capital_pct", 0.0)
        
        # PnL card
        pnl_val_lbl, pnl_sub_lbl = self.metric_cards["Return & Net P&L"]
        pnl_val_lbl.configure(text=f"{ret_pct:+.2f}%", foreground=ACCENT_GREEN if pnl >= 0 else ACCENT_RED)
        pnl_sub_lbl.configure(text=f"INR {pnl:,.2f}")
        
        # Ratios card
        r_val_lbl, r_sub_lbl = self.metric_cards["Sharpe & Sortino"]
        r_val_lbl.configure(text=f"{summary.get('sharpe_ratio', 0.0):.2f}")
        r_sub_lbl.configure(text=f"Sortino: {summary.get('sortino_ratio', 0.0):.2f}")
        
        # Drawdown card
        dd_val_lbl, dd_sub_lbl = self.metric_cards["Max Drawdown"]
        dd_val_lbl.configure(text=f"{summary.get('max_drawdown_pct', 0.0):.2f}%")
        dd_sub_lbl.configure(text=f"INR {summary.get('max_drawdown_value', 0.0):,.0f}")
        
        # Trades card
        t_val_lbl, t_sub_lbl = self.metric_cards["Trades & Win Rate"]
        t_val_lbl.configure(text=f"{summary.get('win_rate_pct', 0.0):.1f}%")
        t_sub_lbl.configure(text=f"{summary.get('total_trades', 0)} Trades | PF: {summary.get('profit_factor', 0.0):.2f}")

    def update_chart(self, equity_curve: list, initial_capital: float):
        """Redraw equity + drawdown subplots using real datetime objects."""
        import pandas as pd

        # ── Parse timestamps into real datetimes ───────────────────────────────
        timestamps = pd.to_datetime([e[0] for e in equity_curve])
        values     = [e[1] for e in equity_curve]

        df = pd.Series(values, index=timestamps)
        peak   = df.cummax()
        dd_pct = ((peak - df) / peak.clip(lower=1)) * 100.0

        # ── Clear both axes ────────────────────────────────────────────────────
        for ax in (self.ax, self.ax_dd):
            ax.clear()
            ax.set_facecolor(BG_CARD)
            ax.grid(True, linestyle="--", alpha=0.3, color="#334155")
            for sp in ax.spines.values():
                sp.set_edgecolor("#334155")

        # ── Panel 1 : Equity curve ─────────────────────────────────────────────
        self.ax.plot(timestamps, values, color=ACCENT, linewidth=1.5, label="Equity")
        self.ax.axhline(y=initial_capital, color=ACCENT_RED,
                        linestyle="--", linewidth=0.9, alpha=0.6, label="Capital")

        self.ax.fill_between(timestamps, initial_capital, values,
                             where=[v >= initial_capital for v in values],
                             facecolor=ACCENT_GREEN, alpha=0.08)
        self.ax.fill_between(timestamps, initial_capital, values,
                             where=[v < initial_capital for v in values],
                             facecolor=ACCENT_RED, alpha=0.08)

        self.ax.set_title("Intraday Equity Curve (INR)",
                          color=FG_LIGHT, fontsize=10, fontweight="bold")
        self.ax.tick_params(colors=FG_MUTED, labelsize=7)
        self.ax.yaxis.set_major_formatter(
            matplotlib.ticker.FuncFormatter(lambda x, _: f"₹{int(x):,}")
        )
        self.ax.legend(facecolor=BG_DARK, edgecolor="#334155",
                       labelcolor=FG_LIGHT, fontsize=7, loc="upper left")

        # Annotate net PnL
        net = values[-1] - initial_capital
        color = ACCENT_GREEN if net >= 0 else ACCENT_RED
        self.ax.annotate(f"₹{net:+,.2f}",
                         xy=(0.99, 0.97), xycoords="axes fraction",
                         ha="right", va="top", fontsize=9, fontweight="bold",
                         color=color)

        # ── Panel 2 : Drawdown % ───────────────────────────────────────────────
        self.ax_dd.fill_between(timestamps, 0, -dd_pct.values,
                                facecolor=ACCENT_RED, alpha=0.35)
        self.ax_dd.plot(timestamps, -dd_pct.values,
                        color="#f87171", linewidth=0.9)
        self.ax_dd.set_title("Drawdown (%)",
                             color=FG_LIGHT, fontsize=9, fontweight="bold")
        self.ax_dd.tick_params(colors=FG_MUTED, labelsize=7)
        max_dd = dd_pct.max()
        self.ax_dd.set_ylim(-max(max_dd * 1.3, 0.5), 0.05)
        self.ax_dd.yaxis.set_major_formatter(
            matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:.1f}%")
        )

        # ── Shared x-axis: proper HH:MM time format ────────────────────────────
        time_fmt = mdates.DateFormatter("%H:%M")
        locator  = mdates.AutoDateLocator(maxticks=10)
        self.ax_dd.xaxis.set_major_formatter(time_fmt)
        self.ax_dd.xaxis.set_major_locator(locator)
        plt.setp(self.ax_dd.xaxis.get_majorticklabels(), rotation=0)
        plt.setp(self.ax.xaxis.get_majorticklabels(), visible=False)

        self.fig.tight_layout()
        self.canvas.draw()

    def update_trades_table(self, trades: list):
        # Clear existing
        for row in self.tree.get_children():
            self.tree.delete(row)
            
        for t in trades:
            entry_time = t.entry_timestamp.split(" ")[1]
            exit_time = t.exit_timestamp.split(" ")[1]
            self.tree.insert("", "end", values=(
                t.instrument,
                t.direction,
                t.quantity,
                entry_time,
                exit_time,
                f"{t.entry_price:.2f}",
                f"{t.exit_price:.2f}",
                f"{t.net_pnl:+.2f}"
            ))

if __name__ == "__main__":
    root = tk.Tk()
    app = StraddleGUIApp(root)
    root.mainloop()
