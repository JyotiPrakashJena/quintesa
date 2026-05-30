# Quintesa - Sector Rotation Trading System

Momentum-based sector rotation system for NIFTY500 stocks with multiple strategy options and comprehensive backtesting.

## Quick Start

```bash
pip install -r requirements.txt
streamlit run frontend/app.py
```

## Initial Setup

1. **Load Universe**: Import NIFTY500 stocks
2. **Update Prices**: Fetch historical price data
3. **Select Strategy**: Choose from 7 available strategies
4. **Run Backtest**: Test strategy performance
5. **Start Trading**: Enable auto-rotation or manual execution

## Configuration

Edit `config.py`:
- `INVESTMENT_PER_STOCK = 5000` - Capital per stock
- `MAX_MONTHLY_CAPITAL = 100000` - Monthly investment limit
- `PAPER_MODE = True` - Enable paper trading mode

## Available Strategies

1. **Adaptive Momentum** - Dynamic momentum with market adaptation
2. **Adaptive Momentum SL** - With stop-loss protection
3. **Alpha Momentum** - Three-regime strategy: bull momentum, bear defensive, deep bear accumulation (buy quality on dip)
4. **Concentrated Momentum** - Focused high-conviction picks
5. **Institutional Alpha** - Multi-factor with regime detection
6. **Momentum Rank** - Classic momentum ranking
7. **Regime Momentum** - Market regime-based selection

## Key Features

### Trading
- Sector rotation (1 stock per sector)
- Monthly rebalancing (1st of month, 9:30 AM)
- Red/Amber list management
- Paper trading mode
- Live P&L tracking

### Backtesting
- Historical simulation engine — scoring delegated to active strategy (regime-aware)
- Compare all strategies at once
- NIFTY50 benchmark comparison
- XIRR calculation
- Win rate & trade analysis

### Strategy Manager
- Switch strategies with one click
- View backtest performance
- Compare returns vs NIFTY
- Expandable strategy details

## Structure

```
backend/
  database.py          # SQLite database layer
  data_layer.py        # Data fetching & processing
  portfolio.py         # Portfolio management
  rotation_engine.py   # Monthly rotation logic
  scheduler.py         # Auto-rotation scheduler
  backtesting.py       # Backtest engine
  benchmark.py         # NIFTY comparison
strategies/
  *.py                 # Strategy implementations
frontend/
  app.py              # Streamlit UI
data/
  quintesa.db         # Main database
  backtest.db         # Backtest results
logs/
  quintesa.log        # Application logs
```

## Usage

### Via Streamlit UI
1. Open app: `streamlit run frontend/app.py`
2. Navigate to desired page
3. Follow on-screen instructions

### Via Python
```python
from strategies import set_active_strategy
from backend.rotation_engine import run_monthly_rotation

# Set strategy
set_active_strategy('institutional_alpha')

# Run rotation
run_monthly_rotation()
```

## Backtesting

### Single Strategy
1. Go to "Backtesting" page
2. Select date range
3. Click "▶️ Run Current"

### All Strategies
1. Go to "Backtesting" page
2. Select date range
3. Click "🚀 Run All"
4. Compare results in table

## Notes

- Uses closing prices (no intraday execution)
- No transaction costs in backtests
- Past performance ≠ future results
- Requires active internet for price updates

## Changelog

### Alpha Momentum — Regime-Aware Rebuild
- Replaced binary bull/bear gate with a **3-regime system** based on NIFTY distance from 200-DMA
- **Bull** (NIFTY ≥ 200-DMA): original skip-1M momentum logic unchanged
- **Bear** (0–10% below 200-DMA): defensive rotation — stocks beating NIFTY on both 3M and 12M, scored on risk-adjusted return (55%), skip-1M momentum (25%), low volatility (20%)
- **Deep Bear** (>10% below 200-DMA): accumulation mode — buys quality stocks on dip; requires strong 12M fundamentals (top 50th pct, beats NIFTY 12M) with recent 3M dip between -25% and 0%; scored on risk-adjusted (50%), 12M strength (30%), low volatility (20%); fallback relaxes dip filter to prevent zero candidates in prolonged downturns
- Backtesting engine fixed: `_score_stocks` now computes only raw metrics and delegates scoring to the active strategy's `pick_top_candidates`, so backtests reflect regime logic correctly
- `get_sector_performance` fixed: computes `quality_score` inline since `calculate_all_returns` returns raw metrics only
