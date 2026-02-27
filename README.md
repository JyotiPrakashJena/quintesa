# Quintesa - Sector Rotation Trading System

Momentum-based sector rotation for NIFTY500 stocks.

## Quick Start

```bash
pip install -r requirements.txt
streamlit run frontend\app.py
```

### Initial Setup
1. Load NIFTY500 Universe
2. Update Price Data
3. Validate & Clean Data
4. Calculate Top Candidates
5. Run Monthly Rotation

## Configuration

`config.py`:
- `INVESTMENT_PER_STOCK = 5000`
- `MAX_MONTHLY_CAPITAL = 100000`
- `PAPER_MODE = True`

## Features

- 12M momentum strategy
- Top 1 stock per sector
- Red/Amber list management
- Auto-rotation (1st of month, 9:30 AM)
- NIFTY50 benchmark comparison
- Live P&L tracking

## Structure

```
backend/
  database.py
  data_layer.py
  strategy.py
  portfolio.py
  rotation_engine.py
  scheduler.py
  benchmark.py
frontend/
  app.py
data/
  quintesa.db
logs/
  quintesa.log
```
