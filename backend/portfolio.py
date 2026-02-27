"""
Quintesa Portfolio Engine
Handles holdings, rotation logic, redlist/amberlist, and capital allocation
"""
import pandas as pd
from datetime import datetime
from backend.database import get_connection
from logger import get_logger
from config import INVESTMENT_PER_STOCK
from backend import cache

logger = get_logger(__name__)

# ============ TASK B3.1: Holdings Management ============

def get_holdings(status=None):
    """Get current holdings, optionally filtered by status"""
    conn = get_connection()
    
    query = "SELECT * FROM holdings"
    if status:
        query += f" WHERE status = '{status}'"
    
    df = pd.read_sql_query(query, conn)
    conn.close()
    
    return df

def add_holding(symbol, sector, status, entry_date, avg_price, quantity, invested_amount):
    """Add new holding to portfolio"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO holdings 
        (symbol, sector, status, entry_date, avg_price, quantity, invested_amount)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (symbol) DO UPDATE SET
        sector = EXCLUDED.sector,
        status = EXCLUDED.status,
        entry_date = EXCLUDED.entry_date,
        avg_price = EXCLUDED.avg_price,
        quantity = EXCLUDED.quantity,
        invested_amount = EXCLUDED.invested_amount
    """, (symbol, sector, status, entry_date, avg_price, quantity, invested_amount))
    
    conn.commit()
    conn.close()
    
    logger.info(f"Added holding: {symbol} ({status})")

def update_holding_status(symbol, new_status):
    """Update status of a holding"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        "UPDATE holdings SET status = %s WHERE symbol = %s",
        (new_status, symbol)
    )
    
    conn.commit()
    conn.close()
    
    logger.info(f"Updated {symbol} status to {new_status}")

def remove_holding(symbol):
    """Remove holding from portfolio"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("DELETE FROM holdings WHERE symbol = %s", (symbol,))
    
    conn.commit()
    conn.close()
    
    logger.info(f"Removed holding: {symbol}")

# ============ TASK B3.2: Rotation Comparator ============

def compare_portfolios(old_active, new_candidates):
    """
    Compare old active holdings with new top candidates
    Returns: to_add, to_move_red, to_hold
    """
    old_symbols = set(old_active['symbol'].tolist()) if not old_active.empty else set()
    new_symbols = set(new_candidates['symbol'].tolist()) if not new_candidates.empty else set()
    
    to_add = new_symbols - old_symbols
    to_move_red = old_symbols - new_symbols
    to_hold = old_symbols & new_symbols
    
    logger.info(f"Rotation: Add={len(to_add)}, MoveRed={len(to_move_red)}, Hold={len(to_hold)}")
    
    return {
        'to_add': list(to_add),
        'to_move_red': list(to_move_red),
        'to_hold': list(to_hold)
    }

# ============ TASK B3.3: Redlist Processor ============

def process_redlist():
    """
    Process redlist: Top 5 by return → Amber, Rest → Sell
    Returns: to_amber, to_sell
    """
    redlist = get_holdings('Red')
    
    if redlist.empty:
        logger.info("Redlist is empty")
        return {'to_amber': [], 'to_sell': []}
    
    # Calculate return since entry
    redlist['return_pct'] = ((redlist['avg_price'] - redlist['avg_price']) / redlist['avg_price']) * 100
    
    # Sort by return descending
    redlist = redlist.sort_values('return_pct', ascending=False)
    
    # Top 5 to Amber, rest to Sell
    to_amber = redlist.head(5)['symbol'].tolist()
    to_sell = redlist.iloc[5:]['symbol'].tolist()
    
    logger.info(f"Redlist: {len(to_amber)} to Amber, {len(to_sell)} to Sell")
    
    return {'to_amber': to_amber, 'to_sell': to_sell}

# ============ TASK B3.4: Amber Processor ============

def process_amberlist(new_candidates):
    """
    Check if Amber stocks are now Top1 in their sector
    Returns: to_activate, to_move_back_red
    """
    amberlist = get_holdings('Amber')
    
    if amberlist.empty:
        logger.info("Amberlist is empty")
        return {'to_activate': [], 'to_move_back_red': []}
    
    new_top_symbols = set(new_candidates['symbol'].tolist())
    
    to_activate = []
    to_move_back_red = []
    
    for _, row in amberlist.iterrows():
        if row['symbol'] in new_top_symbols:
            to_activate.append(row['symbol'])
        else:
            to_move_back_red.append(row['symbol'])
    
    logger.info(f"Amber: {len(to_activate)} to Active, {len(to_move_back_red)} back to Red")
    
    return {'to_activate': to_activate, 'to_move_back_red': to_move_back_red}

# ============ TASK B3.5: Capital Allocator ============

def allocate_capital(symbol, sector, current_price):
    """
    Allocate capital to a stock (max: ₹5000 per stock)
    If price < ₹5000: buy multiple shares (total ≤ ₹5000)
    If price ≥ ₹5000: buy only 1 share
    """
    target_investment = INVESTMENT_PER_STOCK
    
    if current_price >= target_investment:
        # Stock price is higher than threshold, buy only 1 share
        quantity = 1
    else:
        # Stock price is below threshold, buy multiple shares
        quantity = int(target_investment / current_price)
        if quantity < 1:
            quantity = 1
    
    actual_investment = quantity * current_price
    
    logger.info(f"Allocating ₹{actual_investment:.2f} to {symbol} ({quantity} shares @ ₹{current_price})")
    
    return {
        'quantity': quantity,
        'invested_amount': actual_investment,
        'avg_price': current_price
    }

def get_total_deployed_capital():
    """Get total capital currently deployed"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT SUM(invested_amount) FROM holdings WHERE status = 'Active'")
    total = cursor.fetchone()[0] or 0
    
    conn.close()
    return total

# ============ TASK B3.6: XIRR Calculator ============

def calculate_xirr():
    """Calculate XIRR based on transaction log"""
    try:
        from pyxirr import xirr
        
        conn = get_connection()
        
        # Get all transactions
        transactions = pd.read_sql_query(
            "SELECT date, amount, action FROM transactions ORDER BY date",
            conn
        )
        conn.close()
        
        if transactions.empty:
            return 0.0
        
        # Convert to cash flows (BUY = negative, SELL = positive)
        transactions['cash_flow'] = transactions.apply(
            lambda x: -x['amount'] if x['action'] == 'BUY' else x['amount'],
            axis=1
        )
        
        # Add current portfolio value as final cash flow
        current_value = get_portfolio_value()
        today = datetime.now().strftime('%Y-%m-%d')
        
        dates = transactions['date'].tolist() + [today]
        amounts = transactions['cash_flow'].tolist() + [current_value]
        
        xirr_value = xirr(dates, amounts)
        
        logger.info(f"XIRR calculated: {xirr_value * 100:.2f}%")
        return xirr_value * 100
        
    except Exception as e:
        logger.error(f"XIRR calculation failed: {e}")
        return 0.0

def get_live_price(symbol):
    """Get live price from Yahoo Finance with caching"""
    cached = cache.get(f"price_{symbol}")
    if cached:
        return cached
    
    try:
        import yfinance as yf
        from curl_cffi import requests as curl_requests
        
        session = curl_requests.Session(impersonate='chrome')
        session.verify = False
        
        ticker = yf.Ticker(f"{symbol}.NS", session=session)
        data = ticker.history(period="1d")
        
        if not data.empty:
            price = data['Close'].iloc[-1]
            cache.set(f"price_{symbol}", price, 60)
            return price
        return None
    except:
        return None

def get_portfolio_value():
    """Get current portfolio value with live prices from Yahoo Finance"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT symbol, quantity FROM holdings WHERE status = 'Active'")
    holdings = cursor.fetchall()
    conn.close()
    
    if not holdings:
        return 0
    
    total_value = 0
    for symbol, quantity in holdings:
        live_price = get_live_price(symbol)
        if live_price:
            total_value += live_price * quantity
    
    return total_value

# ============ Helper Functions ============

def get_holdings_with_live_prices(status=None):
    """Get holdings with live prices from Yahoo Finance and P&L"""
    holdings = get_holdings(status)
    
    if holdings.empty:
        return holdings
    
    # Batch fetch all prices
    symbols = holdings['symbol'].tolist()
    prices = {sym: get_live_price(sym) or holdings[holdings['symbol']==sym]['avg_price'].iloc[0] 
              for sym in symbols}
    
    # Vectorized calculations
    holdings['current_price'] = holdings['symbol'].map(prices).round(2)
    holdings['current_value'] = (holdings['current_price'] * holdings['quantity']).round(2)
    holdings['pnl'] = (holdings['current_value'] - holdings['invested_amount']).round(2)
    holdings['pnl_%'] = ((holdings['pnl'] / holdings['invested_amount']) * 100).round(2)
    
    return holdings

def get_portfolio_summary():
    """Get portfolio summary with real-time P&L"""
    cached = cache.get('portfolio_summary')
    if cached:
        return cached
    
    holdings = get_holdings()
    
    if holdings.empty:
        return {
            'total_invested': 0,
            'current_value': 0,
            'total_pnl': 0,
            'total_pnl_%': 0,
            'active_count': 0,
            'red_count': 0,
            'amber_count': 0
        }
    
    active = holdings[holdings['status'] == 'Active']
    total_invested = active['invested_amount'].sum()
    
    # Calculate current value using cached prices
    current_value = sum(get_live_price(row['symbol']) * row['quantity'] 
                       if get_live_price(row['symbol']) 
                       else row['invested_amount'] 
                       for _, row in active.iterrows())
    
    total_pnl = current_value - total_invested
    pnl_pct = (total_pnl / total_invested * 100) if total_invested > 0 else 0
    
    result = {
        'total_invested': total_invested,
        'current_value': current_value,
        'total_pnl': total_pnl,
        'total_pnl_%': pnl_pct,
        'active_count': len(active),
        'red_count': len(holdings[holdings['status'] == 'Red']),
        'amber_count': len(holdings[holdings['status'] == 'Amber'])
    }
    
    cache.set('portfolio_summary', result, 60)
    return result
