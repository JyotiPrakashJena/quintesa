# Quintesa - Setup Guide

## 🎯 First Time Setup

### Step 1: Install Python Dependencies

```bash
cd c:\Users\zjenjyo\Documents\Deployments\quintesa
pip install -r requirements.txt
```

### Step 2: Launch Application

```bash
streamlit run frontend\app.py
```

The app will open in your browser at `http://localhost:8501`

### Step 3: Load Data (First Time Only)

In the sidebar, click these buttons in order:

1. **🔄 Load NIFTY500 Universe**
   - Loads stock symbols and sectors
   - Takes ~5 seconds

2. **📊 Update Price Data**
   - Downloads 13 months of price history
   - Takes 5-10 minutes (be patient!)
   - Progress shown in logs

3. **✅ Validate & Clean Data**
   - Removes stocks with insufficient data
   - Takes ~10 seconds

### Step 4: Test the Strategy

4. **🎯 Calculate Top Candidates**
   - Runs momentum calculation
   - Shows top 1 stock per sector
   - View results in "Top Candidates" tab

5. **▶️ Run Monthly Rotation**
   - Generates trade instructions
   - View in "Trade Instructions" tab

6. **✅ Apply Trade Instructions**
   - Updates portfolio (paper mode)
   - Check "Portfolio" tab to see holdings

### Step 5: Enable Automation (Optional)

7. **✅ Enable** (in Automation section)
   - System will auto-run on 1st of each month
   - At 9:30 AM IST
   - Check "Next run" time displayed

---

## 🧪 Testing

### Manual Test Run

Click **🔥 Manual Trigger (Test)** in sidebar to:
- Run complete rotation workflow
- See results in "Execution Log" tab
- Check logs at `logs/quintesa.log`

---

## 📊 Understanding the UI

### Dashboard Tab
- Shows universe size, sectors, portfolio stats
- Visual charts for sector distribution

### Top Candidates Tab
- Lists top momentum stock per sector
- Sorted by 12-month return %

### Portfolio Tab
- Current holdings with status (Active/Red/Amber)
- Filter by status

### Sector Performance Tab
- Average returns by sector
- Helps identify strong/weak sectors

### Trade Instructions Tab
- BUY/SELL/HOLD recommendations
- Status changes (Active ↔ Red ↔ Amber)
- Review before applying

### Execution Log Tab
- Last execution summary
- Historical execution records

---

## ⚙️ Configuration

Edit `config.py` to customize:

```python
# How much to invest per stock
INVESTMENT_PER_STOCK = 5000

# Maximum capital to deploy per month
MAX_MONTHLY_CAPITAL = 100000

# Lookback period for momentum
LOOKBACK_MONTHS = 12

# Paper trading (no real money)
PAPER_MODE = True
```

---

## 🔄 Monthly Workflow

### Automated (if enabled):
1. System runs on 1st of month at 9:30 AM
2. Calculates new top candidates
3. Generates rotation instructions
4. Applies changes to portfolio
5. Logs execution

### Manual:
1. Click "Run Monthly Rotation"
2. Review instructions
3. Click "Apply Trade Instructions"

---

## 📝 Logs

All activity logged to: `logs/quintesa.log`

Check logs for:
- Data loading status
- Strategy calculations
- Rotation decisions
- Errors/warnings

---

## ⚠️ Important Notes

### Paper Mode
- Currently active (no real trades)
- Safe for testing and learning
- Uses simulated prices

### Data Updates
- Run "Update Price Data" monthly
- Keeps 13 months rolling history
- Required for accurate calculations

### Backup
- Database: `data/quintesa.db`
- Backup before major changes
- Contains all portfolio data

---

## 🐛 Troubleshooting

### "No candidates found"
- Ensure price data is updated
- Check universe is loaded
- View logs for errors

### "Price download failed"
- yfinance may be rate-limited
- Wait 5 minutes and retry
- Check internet connection

### "Scheduler not running"
- Check automation is enabled
- Verify next run time shown
- Restart app if needed

### "Database locked"
- Close other connections
- Restart application
- Check file permissions

---

## 🚀 Next Steps

1. **Test thoroughly in paper mode**
   - Run multiple rotations
   - Verify logic is correct
   - Check all calculations

2. **Understand the strategy**
   - Read about momentum investing
   - Review sector rotation concepts
   - Analyze historical results

3. **Prepare for live trading**
   - Choose broker (Zerodha/Upstox/etc.)
   - Get API credentials
   - Implement broker integration

4. **Go live (when ready)**
   - Set PAPER_MODE = False
   - Start with small capital
   - Monitor closely

---

## 📚 Strategy Overview

### What it does:
1. Ranks all NIFTY500 stocks by 12-month momentum
2. Selects top performer from each sector
3. Rotates portfolio monthly
4. Manages Active/Red/Amber lists

### Why it works:
- Momentum: Winners keep winning
- Sector diversification: Reduces risk
- Systematic: Removes emotion
- Disciplined: Monthly rebalancing

---

## 💡 Tips

- Run "Update Price Data" on weekends
- Review logs regularly
- Backup database monthly
- Test changes in paper mode first
- Monitor execution log tab

---

## 🎓 Learning Resources

- Momentum investing basics
- Sector rotation strategies
- Risk management principles
- Position sizing techniques

---

**Ready to start? Follow Step 1 above!** 🚀
