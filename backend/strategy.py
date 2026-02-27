"""
Quintesa Strategy Engine
Momentum + Quality Multi-Factor Ranking
"""
import pandas as pd
import math
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
from backend.database import get_connection
from logger import get_logger
from config import LOOKBACK_MONTHS

logger = get_logger(__name__)

def get_price_on_date(symbol, date, prices_cache=None):
    """Get closing price for a symbol on or before specific date"""
    if prices_cache is not None and symbol in prices_cache:
        # Use cached prices
        symbol_prices = prices_cache[symbol]
        matching = symbol_prices[symbol_prices['date'] <= date]
        if not matching.empty:
            return matching.iloc[-1]['close']
        return None
    
    # Fallback to DB query
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT close FROM prices WHERE symbol = ? AND date <= ? ORDER BY date DESC LIMIT 1",
        (symbol, date)
    )
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else None

def calculate_12m_return(symbol, end_date, prices_cache=None):
    """Calculate 12-month return"""
    try:
        end_price = get_price_on_date(symbol, end_date, prices_cache)
        if not end_price:
            return None
        
        end_dt = datetime.strptime(end_date, '%Y-%m-%d')
        start_dt = end_dt - relativedelta(months=12)
        start_date = start_dt.strftime('%Y-%m-%d')
        
        if prices_cache is not None and symbol in prices_cache:
            symbol_prices = prices_cache[symbol]
            matching = symbol_prices[symbol_prices['date'] >= start_date]
            if not matching.empty:
                start_price = matching.iloc[0]['close']
                return ((end_price - start_price) / start_price) * 100
            return None
        
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT close FROM prices WHERE symbol = ? AND date >= ? ORDER BY date ASC LIMIT 1",
            (symbol, start_date)
        )
        result = cursor.fetchone()
        conn.close()
        
        if not result:
            return None
        
        return ((end_price - result[0]) / result[0]) * 100
    except:
        return None

def calculate_3m_return(symbol, end_date, prices_cache=None):
    """Calculate 3-month return"""
    try:
        end_price = get_price_on_date(symbol, end_date, prices_cache)
        if not end_price:
            return None
        
        end_dt = datetime.strptime(end_date, '%Y-%m-%d')
        start_dt = end_dt - relativedelta(months=3)
        start_date = start_dt.strftime('%Y-%m-%d')
        
        if prices_cache is not None and symbol in prices_cache:
            symbol_prices = prices_cache[symbol]
            matching = symbol_prices[symbol_prices['date'] >= start_date]
            if not matching.empty:
                start_price = matching.iloc[0]['close']
                return ((end_price - start_price) / start_price) * 100
            return None
        
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT close FROM prices WHERE symbol = ? AND date >= ? ORDER BY date ASC LIMIT 1",
            (symbol, start_date)
        )
        result = cursor.fetchone()
        conn.close()
        
        if not result:
            return None
        
        return ((end_price - result[0]) / result[0]) * 100
    except:
        return None

def calculate_volatility(symbol, end_date, prices_cache=None):
    """Calculate annualized volatility"""
    try:
        end_dt = datetime.strptime(end_date, '%Y-%m-%d')
        start_dt = end_dt - relativedelta(months=12)
        start_date = start_dt.strftime('%Y-%m-%d')
        
        if prices_cache is not None and symbol in prices_cache:
            symbol_prices = prices_cache[symbol]
            matching = symbol_prices[
                (symbol_prices['date'] >= start_date) & 
                (symbol_prices['date'] <= end_date)
            ]
            prices = matching['close'].tolist()
        else:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT close FROM prices WHERE symbol = ? AND date >= ? AND date <= ? ORDER BY date",
                (symbol, start_date, end_date)
            )
            prices = [row[0] for row in cursor.fetchall()]
            conn.close()
        
        if len(prices) < 50:
            return None
        
        returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
        volatility = pd.Series(returns).std() * math.sqrt(252)
        return volatility * 100
    except:
        return None

def calculate_momentum_quality_score(symbol, end_date, prices_cache=None):
    """Calculate raw metrics for a stock"""
    return_12m = calculate_12m_return(symbol, end_date, prices_cache)
    return_3m = calculate_3m_return(symbol, end_date, prices_cache)
    volatility = calculate_volatility(symbol, end_date, prices_cache)
    
    if return_12m is None or return_3m is None or volatility is None:
        return None
    
    risk_adj_return = return_12m / volatility if volatility > 0 else 0
    
    metrics = {
        'return_12m_%': round(return_12m, 2),
        'return_3m_%': round(return_3m, 2),
        'volatility_%': round(volatility, 2),
        'risk_adj_return': round(risk_adj_return, 2)
    }
    
    return metrics

def calculate_all_returns(reference_date=None, progress_callback=None):
    """Calculate momentum + quality scores for all stocks using PERCENTILE RANKING"""
    conn = get_connection()
    cursor = conn.cursor()
    
    if not reference_date:
        cursor.execute("SELECT MAX(date) FROM prices")
        reference_date = cursor.fetchone()[0]
        
        if not reference_date:
            logger.error("No price data available")
            conn.close()
            return pd.DataFrame()
    
    logger.info(f"Calculating momentum + quality scores as of {reference_date}")
    
    cursor.execute("SELECT symbol, sector FROM universe")
    stocks = cursor.fetchall()
    
    # Load all prices at once
    prices_df = pd.read_sql_query("SELECT symbol, date, close FROM prices", conn)
    conn.close()
    
    # Create cache dictionary
    prices_cache = {symbol: group for symbol, group in prices_df.groupby('symbol')}
    
    results = []
    total = len(stocks)
    for i, (symbol, sector) in enumerate(stocks):
        if progress_callback:
            progress_callback(i + 1, total, symbol)
        
        metrics = calculate_momentum_quality_score(symbol, reference_date, prices_cache)
        if metrics:
            results.append({
                'symbol': symbol,
                'sector': sector,
                **metrics
            })
    
    df = pd.DataFrame(results)
    
    if df.empty:
        logger.warning("No valid stock data")
        return df
    
    # PERCENTILE RANKING: Normalize all metrics to 0-100 scale
    df['rank_12m'] = df['return_12m_%'].rank(pct=True) * 100
    df['rank_3m'] = df['return_3m_%'].rank(pct=True) * 100
    df['rank_risk_adj'] = df['risk_adj_return'].rank(pct=True) * 100
    
    # Composite Score: 12M (40%) + 3M (20%) + Risk-Adj (40%)
    df['quality_score'] = (
        (df['rank_12m'] * 0.40) +
        (df['rank_3m'] * 0.20) +
        (df['rank_risk_adj'] * 0.40)
    ).round(2)
    
    logger.info(f"Calculated percentile-ranked scores for {len(df)}/{len(stocks)} stocks")
    return df

def rank_by_sector(returns_df):
    """Rank stocks within each sector by quality score"""
    if returns_df.empty:
        logger.warning("No returns data to rank")
        return pd.DataFrame()
    
    ranked = returns_df.sort_values(['sector', 'quality_score'], ascending=[True, False])
    ranked['sector_rank'] = ranked.groupby('sector').cumcount() + 1
    
    logger.info(f"Ranked {len(ranked)} stocks across {ranked['sector'].nunique()} sectors")
    return ranked

def select_top_per_sector(ranked_df):
    """Select top 1 stock from each sector"""
    if ranked_df.empty:
        return pd.DataFrame()
    
    top_stocks = ranked_df[ranked_df['sector_rank'] == 1].copy()
    
    logger.info(f"Selected {len(top_stocks)} top stocks (1 per sector)")
    return top_stocks[['symbol', 'sector', 'quality_score', 'return_12m_%', 'return_3m_%', 'volatility_%', 'risk_adj_return']]

def get_active_candidates(reference_date=None, progress_callback=None):
    """Get new active candidate list using Momentum + Quality strategy"""
    logger.info("=== Starting Momentum + Quality Strategy ===")
    
    returns_df = calculate_all_returns(reference_date, progress_callback)
    
    if returns_df.empty:
        logger.error("No returns calculated")
        return pd.DataFrame()
    
    ranked_df = rank_by_sector(returns_df)
    candidates = select_top_per_sector(ranked_df)
    
    logger.info(f"=== Strategy Complete: {len(candidates)} candidates ===")
    return candidates

def get_sector_performance(reference_date=None, progress_callback=None):
    """Get performance summary by sector"""
    returns_df = calculate_all_returns(reference_date, progress_callback)
    
    if returns_df.empty:
        return pd.DataFrame()
    
    sector_stats = returns_df.groupby('sector').agg({
        'quality_score': ['mean', 'max', 'min'],
        'return_12m_%': ['mean', 'max', 'min'],
        'symbol': 'count'
    }).round(2)
    
    sector_stats.columns = ['avg_score', 'max_score', 'min_score', 'avg_return', 'max_return', 'min_return', 'stock_count']
    sector_stats = sector_stats.reset_index()
    
    return sector_stats.sort_values('avg_score', ascending=False)
