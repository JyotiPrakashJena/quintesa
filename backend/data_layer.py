import requests
import yfinance as yf
import pandas as pd
from backend.database import get_connection
from backend.sector_mapping import get_core_sector
from logger import get_logger
from config import NSE_INDICES_URL, REQUEST_TIMEOUT
from curl_cffi import requests as curl_requests
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = get_logger(__name__)

u_session = curl_requests.Session(impersonate='chrome')
u_session.verify = False

def fetch_nifty500_from_nse():
    try:
        headers = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
        response = requests.get(NSE_INDICES_URL, headers=headers, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        data = response.json()
        
        stocks = []
        for item in data.get('data', []):
            symbol = item.get('symbol')
            sector = item.get('industry') or item.get('sector') or item.get('meta', {}).get('industry') or 'Unknown'
            if symbol:
                stocks.append({'symbol': symbol, 'sector': sector})
        
        logger.info(f"Fetched {len(stocks)} stocks from NSE")
        
        # Check if all sectors are Unknown - if so, return None to use CSV fallback
        unknown_count = sum(1 for s in stocks if s['sector'] == 'Unknown')
        if unknown_count > len(stocks) * 0.9:  # If >90% are Unknown
            logger.warning(f"NSE API returned {unknown_count}/{len(stocks)} stocks with Unknown sector - using CSV fallback")
            return None
        
        return stocks
    except Exception as e:
        logger.error(f"Failed to fetch from NSE: {e}")
        return None

def load_universe_from_csv(csv_path):
    try:
        logger.info(f"Loading from CSV: {csv_path}")
        df = pd.read_csv(csv_path)
        stocks = df.to_dict('records')
        logger.info(f"DEBUG - First 3 stocks from CSV: {stocks[:3]}")
        logger.info(f"Loaded {len(stocks)} stocks from CSV")
        return stocks
    except Exception as e:
        logger.error(f"Failed to load CSV: {e}")
        return None

def save_universe_to_csv(stocks, csv_path):
    try:
        logger.info(f"Saving {len(stocks)} stocks to CSV")
        df = pd.DataFrame(stocks)
        df.to_csv(csv_path, index=False)
        logger.info(f"Saved {len(stocks)} stocks to CSV")
    except Exception as e:
        logger.error(f"Failed to save CSV: {e}")

def save_universe_to_db(stocks):
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("DELETE FROM universe")
    cursor.executemany("INSERT INTO universe (symbol, sector) VALUES (?, ?)",
                       [(s['symbol'], s.get('sector', 'Unknown')) for s in stocks
                        if s['symbol'] not in ('NIFTY500', 'NIFTY 500')
                        and not s['symbol'].startswith('$')
                        and ' ' not in s['symbol']])
    
    conn.commit()
    conn.close()
    logger.info(f"Saved {len(stocks)} stocks to database")

def load_universe():
    logger.info("Starting load_universe()")
    stocks = fetch_nifty500_from_nse()
    
    if not stocks:
        logger.warning("NSE fetch failed, trying CSV fallback")
        stocks = load_universe_from_csv("data/nifty500.csv")
    else:
        logger.info("NSE fetch succeeded, saving to CSV")
        save_universe_to_csv(stocks, "data/nifty500.csv")
    
    if stocks:
        save_universe_to_db(stocks)
        return True
    
    logger.error("Failed to load universe from all sources")
    return False

def download_price_data(symbol, start_date):
    try:
        import contextlib, io
        with contextlib.redirect_stderr(io.StringIO()):
            stock_data = yf.Ticker(f"{symbol}.NS", session=u_session).history(period="1y")
        if stock_data.empty:
            return None
        try:
            stock_data = stock_data.tz_localize(None)
        except TypeError:
            stock_data = stock_data.tz_convert(None)
        stock_data.columns = ["open", "high", "low", "close", "volume", "dividends", "Stock Splits"]
        
        df = stock_data[['close']].reset_index()
        df.columns = ['date', 'close']
        df['symbol'] = symbol
        df['date'] = pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d')
        
        return df
    except Exception:
        return None

def save_prices_to_db(df):
    conn = get_connection()
    cursor = conn.cursor()
    
    symbol = df['symbol'].iloc[0]
    cursor.execute("DELETE FROM prices WHERE symbol = ?", (symbol,))
    
    for _, row in df.iterrows():
        cursor.execute(
            "INSERT INTO prices (symbol, date, close) VALUES (?, ?, ?)",
            (row['symbol'], str(row['date']), float(row['close']))
        )
    
    conn.commit()
    conn.close()

def update_prices():
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT symbol FROM universe")
    symbols = [row[0] for row in cursor.fetchall()]
    conn.close()
    
    logger.info(f"Updating prices for {len(symbols)} stocks (1 year data)")
    
    success_count = 0
    
    def fetch_and_save(symbol):
        df = download_price_data(symbol, None)
        if df is not None:
            save_prices_to_db(df)
            return True
        return False
    
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_and_save, symbol): symbol for symbol in symbols}
        for future in as_completed(futures):
            if future.result():
                success_count += 1
    
    logger.info(f"Updated prices for {success_count}/{len(symbols)} stocks")
    return success_count

def validate_stock_data(symbol):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(DISTINCT date) FROM prices WHERE symbol = ?", (symbol,))
    count = cursor.fetchone()[0]
    conn.close()
    return count >= 150

def remove_invalid_stocks():
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT symbol, sector FROM universe")
    stocks = cursor.fetchall()
    logger.info(f"Starting validation of {len(stocks)} stocks...")
    
    removed = []
    updated = 0
    
    for symbol, nse_sector in stocks:
        cursor.execute("SELECT COUNT(DISTINCT date) FROM prices WHERE symbol = ?", (symbol,))
        count = cursor.fetchone()[0]
        
        if count < 150:
            cursor.execute("DELETE FROM universe WHERE symbol = ?", (symbol,))
            removed.append(f"{symbol} ({count} days)")
            logger.info(f"Removed {symbol}: only {count} days of data (need 150+)")
            continue
        
        core_sector = get_core_sector(nse_sector)
        logger.info(f"{symbol}: '{nse_sector}' -> '{core_sector}'")
        
        if core_sector == 'Unknown':
            cursor.execute("DELETE FROM universe WHERE symbol = ?", (symbol,))
            removed.append(f"{symbol} (Unknown sector)")
            logger.warning(f"Removed {symbol}: Unknown sector '{nse_sector}'")
        else:
            cursor.execute("UPDATE universe SET sector = ? WHERE symbol = ?", (core_sector, symbol))
            updated += 1
    
    conn.commit()
    conn.close()
    
    logger.info(f"Validation complete: {updated} stocks kept, {len(removed)} removed")
    return removed

def get_universe_stats():
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM universe")
    total = cursor.fetchone()[0]
    
    cursor.execute("SELECT sector, COUNT(*) FROM universe GROUP BY sector")
    sectors = cursor.fetchall()
    
    conn.close()
    
    return {'total': total, 'sectors': dict(sectors)}
