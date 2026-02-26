# 📈 Quintesa - Sector Rotation Trading System

A momentum-based sector rotation trading system for NIFTY500 stocks.

## 🚀 Quick Start

### 1. Install Dependencies
```bash
cd c:\Users\zjenjyo\Documents\Deployments\quintesa
pip install -r requirements.txt
```

### 2. Run the Application
```bash
streamlit run frontend\app.py
```

### 3. Initial Setup (in UI)
1. Click "🔄 Load NIFTY500 Universe"
2. Click "📊 Update Price Data" (takes 5-10 minutes)
3. Click "✅ Validate & Clean Data"
4. Click "🎯 Calculate Top Candidates"
5. Click "▶️ Run Monthly Rotation"
6. Review instructions and click "✅ Apply Trade Instructions"

### 4. Enable Automation
- Click "✅ Enable" in Automation section
- System will auto-run on 1st of each month at 9:30 AM IST

## 📁 Project Structure

```
quintesa/
├── backend/
│   ├── database.py         # Database schema & connection
│   ├── data_layer.py       # NIFTY500 loader, price collector
│   ├── strategy.py         # 12M momentum, sector ranking
│   ├── portfolio.py        # Holdings, rotation logic
│   ├── rotation_engine.py  # Complete rotation workflow
│   ├── broker.py           # Broker API wrapper (placeholder)
│   ├── executor.py         # Trade execution with safety
│   └── scheduler.py        # Auto-trigger scheduler
├── frontend/
│   └── app.py             # Streamlit UI
├── data/
│   ├── nifty500.csv       # Fallback stock list
│   └── quintesa.db        # SQLite database
├── logs/
│   └── quintesa.log       # Application logs
├── config.py              # Configuration
├── logger.py              # Logging utility
├── test_runner.py         # Backend test script
└── requirements.txt       # Dependencies
```

## ✅ Completed Features

### Phase 1 - Data Layer ✓
- **B1.1**: NIFTY500 Universe Loader (NSE API + CSV fallback)
- **B1.2**: Price Data Collector (yfinance, 13 months rolling)
- **B1.3**: Data Validation (12-month history check)

### Phase 2 - Strategy Engine ✓
- **B2.1**: Rolling 12M Return Calculator
- **B2.2**: Sector Ranking Engine (Top 1 per sector)

### Phase 3 - Portfolio Engine ✓
- **B3.1**: Holdings Table Management
- **B3.2**: Rotation Comparator (Add/Red/Hold logic)
- **B3.3**: Redlist Processor (Top 5 → Amber, Rest → Sell)
- **B3.4**: Amber Processor (Promote to Active if Top1)
- **B3.5**: Capital Allocator (₹5,000 per stock)
- **B3.6**: XIRR Calculator

### Phase 4 - Execution Layer ✓
- **B4.1**: Trade Instruction Generator
- **B4.2**: Broker API Wrapper (placeholder for Zerodha/Upstox/etc.)
- **B4.3**: Safety Layer
  - Max monthly capital guard
  - Duplicate execution prevention
  - Emergency stop flag
  - Execution mode validation

### Phase 5 - Scheduler ✓
- **B5.1**: Auto-trigger on 1st of month (9:30 AM IST)
- **B5.2**: Run log manager
- **B5.3**: Enable/Disable automation
- **B5.4**: Manual trigger for testing

### Complete Rotation Engine ✓
- Orchestrates full monthly rotation workflow
- Generates trade instructions (BUY/SELL/HOLD)
- Paper mode execution
- Execution history tracking

## 🔧 Configuration

Edit `config.py` to customize:

```python
# Investment settings
INVESTMENT_PER_STOCK = 5000
MAX_MONTHLY_CAPITAL = 100000

# Strategy settings
LOOKBACK_MONTHS = 12
MIN_HISTORY_MONTHS = 13

# Execution mode
PAPER_MODE = True  # Set to False for live trading
```

## 🧪 Testing

### Backend Tests
```bash
python test_runner.py
```

### Manual Rotation Test
- In UI, click "🔥 Manual Trigger (Test)" in sidebar
- Check logs in `logs/quintesa.log`

## 📊 UI Features

### 1. Dashboard Tab
- Universe statistics
- Portfolio summary
- Sector distribution
- Portfolio status breakdown

### 2. Top Candidates Tab
- View top 1 stock per sector
- Sorted by 12M momentum

### 3. Portfolio Tab
- Current holdings (Active/Red/Amber)
- Filter by status

### 4. Sector Performance Tab
- Average, max, min returns by sector
- Stock count per sector

### 5. Trade Instructions Tab
- BUY/SELL/HOLD lists
- Status change recommendations
- Review before applying

### 6. Execution Log Tab
- Last execution details
- Recent execution history
- Status tracking

## 🔒 Safety Features

1. **Capital Limits**: Prevents exceeding monthly capital limit
2. **Duplicate Prevention**: Blocks multiple executions on same day
3. **Emergency Stop**: Manual kill switch
4. **Paper Mode**: Test without real money
5. **Execution Logging**: Full audit trail

## 🔄 Rotation Workflow

```
1. Calculate 12M returns for all stocks
2. Rank stocks within each sector
3. Select Top 1 per sector
4. Compare with current Active holdings
5. Process Redlist (Top 5 → Amber, Rest → Sell)
6. Process Amberlist (Promote if Top1)
7. Generate trade instructions
8. Apply to portfolio
9. Execute trades (if enabled)
10. Log execution
```

## 📝 Logs

Check `logs/quintesa.log` for:
- Data loading events
- Strategy calculations
- Rotation decisions
- Trade executions
- Errors and warnings

## 🚀 Going Live

### Prerequisites
1. Choose broker (Zerodha/Upstox/Angel One/etc.)
2. Get API credentials
3. Test thoroughly in paper mode

### Steps
1. Implement broker-specific API in `backend/broker.py`
2. Set `PAPER_MODE = False` in `config.py`
3. Test with small capital first
4. Enable automation

## ⚠️ Important Notes

- **Paper Mode**: Currently active. No real trades executed.
- **Broker Integration**: Placeholder ready. Implement for your broker.
- **Scheduler**: Runs on 1st of month at 9:30 AM IST.
- **Data Updates**: Run "Update Price Data" regularly.
- **Backup**: Database is in `data/quintesa.db` - backup regularly.

## 🐛 Troubleshooting

### No candidates found
- Ensure price data is updated
- Check logs for errors
- Verify universe is loaded

### Scheduler not running
- Check if automation is enabled
- Verify next run time in UI
- Check logs for errors

### Price data download fails
- yfinance may be rate-limited
- Try again after some time
- Check internet connection

## 📞 Support

Check logs first: `logs/quintesa.log`

All errors are logged with full stack traces for debugging.
