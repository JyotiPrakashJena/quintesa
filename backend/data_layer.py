"""
Quintesa Data Layer
Handles NIFTY500 universe loading, price data collection, and validation
"""
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
from backend.database import get_connection
from backend.sector_mapping import get_core_sector
from logger import get_logger
from config import NSE_INDICES_URL, REQUEST_TIMEOUT, MIN_HISTORY_MONTHS
from curl_cffi import requests as curl_requests

logger = get_logger(__name__)

# Create session for yfinance
u_session = curl_requests.Session(impersonate='chrome')
u_session.verify = False

# ============ TASK B1.1: NIFTY500 Universe Loader ============

def fetch_nifty500_from_nse():
    """Fetch NIFTY500 stocks from NSE API"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0',
            'Accept': 'application/json'
        }
        response = requests.get(NSE_INDICES_URL, headers=headers, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        data = response.json()
        
        stocks = []
        for item in data.get('data', []):
            symbol = item.get('symbol')
            # Try different field names for sector
            sector = item.get('industry') or item.get('sector') or item.get('meta', {}).get('industry') or 'Unknown'
            
            if symbol:
                stocks.append({'symbol': symbol, 'sector': sector})
        
        # DEBUG: Log first 3 items with sectors
        logger.info(f"DEBUG - First 3 stocks from NSE: {stocks[:3]}")
        
        logger.info(f"Fetched {len(stocks)} stocks from NSE")
        return stocks
    except Exception as e:
        logger.error(f"Failed to fetch from NSE: {e}")
        return None

def load_universe_from_csv(csv_path):
    """Load NIFTY500 from CSV file (fallback)"""
    try:
        logger.info(f"DEBUG - Loading from CSV: {csv_path}")
        df = pd.read_csv(csv_path)
        stocks = df.to_dict('records')
        logger.info(f"DEBUG - First 3 stocks from CSV: {stocks[:3]}")
        logger.info(f"Loaded {len(stocks)} stocks from CSV")
        return stocks
    except Exception as e:
        logger.error(f"Failed to load CSV: {e}")
        return None

def save_universe_to_csv(stocks, csv_path):
    """Save universe to CSV for future fallback"""
    try:
        logger.info(f"DEBUG - Saving to CSV. First 3 stocks: {stocks[:3]}")
        df = pd.DataFrame(stocks)
        df.to_csv(csv_path, index=False)
        logger.info(f"Saved {len(stocks)} stocks to CSV")
    except Exception as e:
        logger.error(f"Failed to save CSV: {e}")

def save_universe_to_db(stocks):
    """Save stock universe to database"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("DELETE FROM universe")
    
    # Batch insert with ON CONFLICT
    values = [(stock['symbol'], stock.get('sector', 'Unknown')) for stock in stocks]
    cursor.executemany(
        "INSERT INTO universe (symbol, sector) VALUES (%s, %s) ON CONFLICT (symbol) DO UPDATE SET sector = EXCLUDED.sector",
        values
    )
    
    conn.commit()
    conn.close()
    logger.info(f"Saved {len(stocks)} stocks to database")

def load_universe():
    """Main function to load NIFTY500 universe"""
    logger.info("DEBUG - Starting load_universe()")
    stocks = fetch_nifty500_from_nse()
    
    if not stocks:
        logger.warning("NSE fetch failed, trying CSV fallback")
        stocks = load_universe_from_csv("data/nifty500.csv")
    else:
        logger.info("DEBUG - NSE fetch succeeded, saving to CSV")
        # Save to CSV for future fallback
        save_universe_to_csv(stocks, "data/nifty500.csv")
    
    if stocks:
        save_universe_to_db(stocks)
        return True
    
    logger.error("Failed to load universe from all sources")
    return False

# ============ TASK B1.2: Price Data Collector ============

def download_price_data(symbol, start_date):
    """Download price data for a single stock"""
    try:
        stock_data = yf.Ticker(f"{symbol}.NS", session=u_session).history(period="1y").tz_localize(None)
        
        if stock_data.empty:
            logger.warning(f"No data for {symbol}")
            return None
        
        df = stock_data[['Close']].reset_index()
        df.columns = ['date', 'close']
        df['symbol'] = symbol
        df['date'] = pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d')
        
        return df
    except Exception as e:
        logger.warning(f"No data for {symbol}: {e}")
        return None

def save_prices_to_db(df):
    """Save price data to database"""
    conn = get_connection()
    cursor = conn.cursor()
    
    symbol = df['symbol'].iloc[0]
    cursor.execute("DELETE FROM prices WHERE symbol = %s", (symbol,))
    
    # Batch insert
    values = [(row['symbol'], str(row['date']), float(row['close'])) for _, row in df.iterrows()]
    cursor.executemany(
        "INSERT INTO prices (symbol, date, close) VALUES (%s, %s, %s)",
        values
    )
    
    conn.commit()
    conn.close()

def update_prices():
    """Update price data for all stocks in universe"""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT symbol FROM universe")
    symbols = [row[0] for row in cursor.fetchall()]
    conn.close()
    
    logger.info(f"Updating prices for {len(symbols)} stocks (1 year data)")
    
    success_count = 0
    
    def download_and_save(symbol):
        df = download_price_data(symbol, None)
        if df is not None:
            save_prices_to_db(df)
            return True
        return False
    
    # Parallel downloads (10 at a time)
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(download_and_save, sym): sym for sym in symbols}
        for future in as_completed(futures):
            if future.result():
                success_count += 1
    
    logger.info(f"Updated prices for {success_count}/{len(symbols)} stocks")
    return success_count

# ============ TASK B1.3: Data Validation ============

def validate_stock_data(symbol):
    """Check if stock has minimum 12 months of data"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT COUNT(DISTINCT date) FROM prices WHERE symbol = %s",
        (symbol,)
    )
    count = cursor.fetchone()[0]
    conn.close()
    
    return count >= 200

def remove_invalid_stocks():
    """Remove stocks without sufficient history, map to core sectors, and remove Unknown"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT symbol, sector FROM universe")
    stocks = cursor.fetchall()
    
    removed = []
    updated = 0
    
    for symbol, nse_sector in stocks:
        # Check data validity
        if not validate_stock_data(symbol):
            cursor.execute("DELETE FROM universe WHERE symbol = %s", (symbol,))
            removed.append(f"{symbol} (insufficient data)")
            logger.info(f"Removed {symbol}: insufficient data")
            continue
        
        # Map to core sector
        core_sector = get_core_sector(nse_sector)
        
        # Remove if Unknown core sector
        if core_sector == 'Unknown':
            cursor.execute("DELETE FROM universe WHERE symbol = %s", (symbol,))
            removed.append(f"{symbol} (Unknown sector: {nse_sector})")
            logger.info(f"Removed {symbol}: Unknown sector '{nse_sector}'")
        else:
            # Update to core sector
            cursor.execute("UPDATE universe SET sector = %s WHERE symbol = %s", (core_sector, symbol))
            updated += 1
    
    conn.commit()
    conn.close()
    
    logger.info(f"Validation complete: {updated} stocks mapped to core sectors, {len(removed)} removed")
    return removed

def get_universe_stats():
    """Get universe statistics"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM universe")
    total = cursor.fetchone()[0]
    
    cursor.execute("SELECT sector, COUNT(*) FROM universe GROUP BY sector")
    sectors = cursor.fetchall()
    
    conn.close()
    
    return {'total': total, 'sectors': dict(sectors)}
