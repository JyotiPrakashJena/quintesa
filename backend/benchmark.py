"""
NIFTY50 Benchmark Comparison
Calculate and compare portfolio performance against NIFTY50
"""
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
from backend.database import get_connection
from logger import get_logger
from curl_cffi import requests as curl_requests
from backend import cache

logger = get_logger(__name__)

# Create session for yfinance
u_session = curl_requests.Session(impersonate='chrome')
u_session.verify = False

def get_nifty50_returns(start_date=None):
    """Get NIFTY50 returns for comparison"""
    try:
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=365)).strftime('%Y-%m-%d')
        
        nifty = yf.Ticker("^NSEI", session=u_session)
        hist = nifty.history(start=start_date).tz_localize(None)
        
        if hist.empty:
            return None
        
        start_price = hist['Close'].iloc[0]
        current_price = hist['Close'].iloc[-1]
        returns = ((current_price - start_price) / start_price) * 100
        
        return {
            'start_price': start_price,
            'current_price': current_price,
            'returns_%': returns,
            'start_date': hist.index[0].strftime('%Y-%m-%d'),
            'current_date': hist.index[-1].strftime('%Y-%m-%d'),
            'history': hist
        }
    except Exception as e:
        logger.error(f"Failed to fetch NIFTY50 data: {e}")
        return None

def calculate_portfolio_vs_nifty():
    """Compare portfolio vs NIFTY50 - both treated as parallel investments"""
    cached = cache.get('nifty_comparison')
    if cached:
        return cached
    
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT symbol, entry_date, invested_amount, quantity, avg_price
            FROM holdings 
            WHERE status = 'Active'
        """)
        portfolio_entries = cursor.fetchall()
        
        if not portfolio_entries:
            return None
        
        from backend.portfolio import get_live_price
        
        total_invested = sum([entry[2] for entry in portfolio_entries])
        total_current_value = sum(
            entry[3] * (get_live_price(entry[0]) or entry[4])
            for entry in portfolio_entries
        )
        
        quintesa_pnl = total_current_value - total_invested
        quintesa_returns = (quintesa_pnl / total_invested * 100) if total_invested > 0 else 0
        
        earliest_date = min([entry[1] for entry in portfolio_entries])
        nifty = yf.Ticker("^NSEI", session=u_session)
        nifty_hist = nifty.history(start=earliest_date).tz_localize(None)
        
        if nifty_hist.empty:
            return None
        
        nifty_current_price = nifty_hist['Close'].iloc[-1]
        nifty_total_units = 0
        
        for entry in portfolio_entries:
            entry_date_dt = pd.to_datetime(entry[1])
            
            if entry_date_dt in nifty_hist.index:
                nifty_entry_price = nifty_hist.loc[entry_date_dt, 'Close']
            else:
                nearest_idx = nifty_hist.index.get_indexer([entry_date_dt], method='nearest')[0]
                nifty_entry_price = nifty_hist.iloc[nearest_idx]['Close']
            
            nifty_total_units += entry[2] / nifty_entry_price
        
        nifty_current_value = nifty_total_units * nifty_current_price
        nifty_pnl = nifty_current_value - total_invested
        nifty_returns = (nifty_pnl / total_invested * 100) if total_invested > 0 else 0
        
        result = {
            'total_invested': total_invested,
            'nifty': {
                'invested': total_invested,
                'current_value': nifty_current_value,
                'pnl': nifty_pnl,
                'returns_%': nifty_returns,
                'units': nifty_total_units,
                'current_price': nifty_current_price
            },
            'quintesa': {
                'invested': total_invested,
                'current_value': total_current_value,
                'pnl': quintesa_pnl,
                'returns_%': quintesa_returns
            },
            'outperformance_%': quintesa_returns - nifty_returns
        }
        
        cache.set('nifty_comparison', result, 60)
        return result
    except Exception as e:
        logger.error(f"Failed to calculate comparison: {e}")
        return None
    finally:
        conn.close()
