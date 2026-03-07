import pandas as pd
import numpy as np
import yfinance as yf
from backend.database import get_connection

METADATA = {
    "id": "institutional_alpha",
    "name": "Institutional Alpha Momentum",
    "description": (
        "Multi-factor strategy combining price momentum patterns, quality fundamentals, "
        "momentum strength, and risk management. Regime-adaptive weighting shifts between "
        "BULL (momentum focus), VOLATILE (quality focus), and BEAR (quality defense). "
        "Uses price acceleration, stability, and relative strength for edge."
    ),
    "factors": [
        "Price Momentum Patterns (Acceleration, Stability, Trend)",
        "Quality Fundamentals (Risk-adjusted returns, Consistency)",
        "Price Momentum (Skip-1M, Relative Strength)",
        "Risk Management (Volatility control, Drawdown limits)",
        "Regime Detection (NIFTY 200DMA + Volatility)",
        "Sector Momentum Overlay"
    ],
    "weights": {
        "Momentum Patterns": "25-35% (regime dependent)",
        "Quality": "20-50% (regime dependent)",
        "Momentum": "20-40% (regime dependent)",
        "Risk": "10-20% (regime dependent)"
    },
    "swap_threshold": 12,
}


def _nifty_series(ref_date=None, nifty_hist=None) -> pd.Series:
    if nifty_hist is not None and not nifty_hist.empty:
        s = nifty_hist.set_index('date')['close']
        return s[s.index <= ref_date] if ref_date else s
    try:
        hist = yf.Ticker("^NSEI").history(period="400d")
        if hist.empty:
            return pd.Series(dtype=float)
        try:
            hist = hist.tz_localize(None)
        except TypeError:
            hist = hist.tz_convert(None)
        s = hist["Close"]
        return s[s.index <= pd.Timestamp(ref_date)] if ref_date else s
    except Exception:
        return pd.Series(dtype=float)


def _detect_regime(nifty: pd.Series) -> str:
    """Enhanced regime detection: BULL, VOLATILE, BEAR"""
    if len(nifty) < 200:
        return "BULL"
    
    current = float(nifty.iloc[-1])
    ma200 = float(nifty.tail(200).mean())
    
    # BEAR: Price below 200 DMA
    if current < ma200:
        return "BEAR"
    
    # Calculate volatility proxy (VIX substitute)
    returns = nifty.pct_change().tail(20)
    volatility = returns.std() * np.sqrt(252) * 100
    
    # VOLATILE: Above 200 DMA but high volatility (>20%) or recent drawdown
    if volatility > 20:
        return "VOLATILE"
    
    # Check for recent drawdown
    recent_high = nifty.tail(63).max()
    drawdown = ((current - recent_high) / recent_high) * 100
    if drawdown < -8:
        return "VOLATILE"
    
    return "BULL"


def _nifty_12m_return(nifty: pd.Series) -> float:
    if len(nifty) < 252:
        return 0.0
    return (float(nifty.iloc[-1]) - float(nifty.iloc[-252])) / float(nifty.iloc[-252]) * 100


def _calculate_smart_money_score(df: pd.DataFrame, ref_date: str) -> pd.DataFrame:
    """Score based on price momentum patterns (proxy for institutional interest)"""
    conn = get_connection()
    
    for idx, row in df.iterrows():
        symbol = row['symbol']
        
        # Get price data for last 60 days
        query = """
            SELECT date, close
            FROM prices 
            WHERE symbol = ? AND date <= ?
            ORDER BY date DESC LIMIT 60
        """
        price_data = pd.read_sql_query(query, conn, params=(symbol, ref_date))
        
        if len(price_data) < 30:
            df.at[idx, 'smart_money_score'] = 0
            continue
        
        # Price momentum acceleration (recent vs older)
        recent_ret = (price_data.head(20)['close'].iloc[0] / price_data.head(20)['close'].iloc[-1] - 1) * 100
        older_ret = (price_data.tail(20)['close'].iloc[0] / price_data.tail(20)['close'].iloc[-1] - 1) * 100
        momentum_accel = recent_ret - older_ret
        
        # Price stability (lower volatility = institutional accumulation)
        returns = price_data['close'].pct_change().dropna()
        stability = 100 - (returns.std() * 100 * 10)  # Inverted volatility
        stability = max(0, min(100, stability))
        
        # Trend strength (consistent upward movement)
        price_data['ma_20'] = price_data['close'].rolling(20).mean()
        if len(price_data) >= 20:
            trend_strength = ((price_data['close'].iloc[0] / price_data['ma_20'].iloc[0] - 1) * 100)
            trend_strength = max(0, min(100, trend_strength * 10))
        else:
            trend_strength = 0
        
        # Composite smart money score
        smart_score = (
            max(0, momentum_accel) * 0.40 +
            stability * 0.30 +
            trend_strength * 0.30
        )
        
        df.at[idx, 'smart_money_score'] = max(0, min(100, smart_score))
    
    conn.close()
    return df


def _calculate_quality_score(df: pd.DataFrame) -> pd.DataFrame:
    """Quality based on risk-adjusted returns and consistency"""
    
    # Return consistency (lower volatility = higher quality)
    df['return_consistency'] = df['return_12m_%'] / (df['volatility_%'] + 0.01)
    
    # Drawdown resilience (3M return as proxy for recent strength)
    df['recent_strength'] = df['return_3m_%']
    
    # Risk-adjusted return (already calculated)
    df['risk_quality'] = df['risk_adj_return']
    
    # Rank each component
    df['rank_consistency'] = df['return_consistency'].rank(pct=True) * 100
    df['rank_recent'] = df['recent_strength'].rank(pct=True) * 100
    df['rank_risk_quality'] = df['risk_quality'].rank(pct=True) * 100
    
    # Composite quality score
    df['quality_score'] = (
        df['rank_consistency'] * 0.35 +
        df['rank_recent'] * 0.30 +
        df['rank_risk_quality'] * 0.35
    ).round(2)
    
    return df


def _calculate_momentum_score(df: pd.DataFrame, nifty_ret: float) -> pd.DataFrame:
    """Enhanced momentum with skip-1M and relative strength"""
    
    # Skip-1M momentum (avoid mean reversion)
    df['skip_mom'] = df['return_12m_%'] - (df['return_3m_%'] / 3)
    
    # Relative strength vs NIFTY
    df['relative_strength'] = df['return_12m_%'] - nifty_ret
    
    # 52-week high proximity (breakout potential)
    df['momentum_strength'] = df['return_12m_%']
    
    # Rank components
    df['rank_skip_mom'] = df['skip_mom'].rank(pct=True) * 100
    df['rank_rs'] = df['relative_strength'].rank(pct=True) * 100
    df['rank_mom_strength'] = df['momentum_strength'].rank(pct=True) * 100
    
    # Composite momentum score
    df['momentum_score'] = (
        df['rank_skip_mom'] * 0.40 +
        df['rank_rs'] * 0.35 +
        df['rank_mom_strength'] * 0.25
    ).round(2)
    
    return df


def _calculate_risk_score(df: pd.DataFrame) -> pd.DataFrame:
    """Risk management score - lower risk = higher score"""
    
    # Volatility score (inverted - lower vol = higher score)
    df['rank_vol_inv'] = (100 - df['volatility_%'].rank(pct=True) * 100)
    
    # Drawdown protection (positive 3M return = lower recent drawdown)
    df['drawdown_protection'] = df['return_3m_%'].clip(lower=0)
    df['rank_dd_protection'] = df['drawdown_protection'].rank(pct=True) * 100
    
    # Stability (risk-adjusted return as proxy)
    df['rank_stability'] = df['risk_adj_return'].rank(pct=True) * 100
    
    # Composite risk score
    df['risk_score'] = (
        df['rank_vol_inv'] * 0.40 +
        df['rank_dd_protection'] * 0.35 +
        df['rank_stability'] * 0.25
    ).round(2)
    
    return df


def _calculate_sector_momentum(df: pd.DataFrame) -> pd.DataFrame:
    """Boost scores for stocks in strong sectors"""
    
    # Calculate sector average momentum
    sector_momentum = df.groupby('sector')['return_12m_%'].mean()
    sector_momentum_rank = sector_momentum.rank(pct=True) * 100
    
    # Map back to stocks
    df['sector_momentum'] = df['sector'].map(sector_momentum_rank)
    
    return df


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    """Main strategy logic with regime-adaptive scoring"""
    
    # Get NIFTY data and detect regime
    nifty = _nifty_series(ref_date, nifty_hist)
    regime = _detect_regime(nifty)
    nifty_ret = _nifty_12m_return(nifty)
    
    # Set swap threshold based on regime
    METADATA['swap_threshold'] = 15 if regime == "VOLATILE" else 12
    
    d = df.copy()
    
    # Base filters (all regimes)
    d = d[d['return_12m_%'] > nifty_ret]  # Beat NIFTY
    d = d[d['return_3m_%'] > -5]  # Not in freefall
    
    if d.empty:
        return pd.DataFrame(columns=df.columns)
    
    # BEAR regime: Ultra-defensive
    if regime == "BEAR":
        d = d[d['return_3m_%'] > 0]  # Positive recent return
        d = d[d['volatility_%'] < d['volatility_%'].median()]  # Low volatility only
    
    # Calculate all scores
    d = _calculate_smart_money_score(d, ref_date or pd.Timestamp.now().strftime('%Y-%m-%d'))
    d = _calculate_quality_score(d)
    d = _calculate_momentum_score(d, nifty_ret)
    d = _calculate_risk_score(d)
    d = _calculate_sector_momentum(d)
    
    # Regime-adaptive weighting
    if regime == "BULL":
        # Momentum focus
        d['final_score'] = (
            d['smart_money_score'] * 0.25 +  # Price patterns
            d['quality_score'] * 0.20 +
            d['momentum_score'] * 0.40 +
            d['risk_score'] * 0.15
        )
    elif regime == "VOLATILE":
        # Quality + Price Patterns focus
        d['final_score'] = (
            d['smart_money_score'] * 0.35 +  # Price patterns
            d['quality_score'] * 0.35 +
            d['momentum_score'] * 0.20 +
            d['risk_score'] * 0.10
        )
    else:  # BEAR
        # Maximum quality and risk management
        d['final_score'] = (
            d['smart_money_score'] * 0.20 +  # Price patterns
            d['quality_score'] * 0.50 +
            d['momentum_score'] * 0.10 +
            d['risk_score'] * 0.20
        )
    
    # Sector momentum boost (10% bonus for top sectors)
    d['final_score'] = d['final_score'] * (1 + d['sector_momentum'] / 1000)
    d['final_score'] = d['final_score'].round(2)
    
    # Rank and select top 1 per sector
    ranked = d.sort_values(['sector', 'final_score'], ascending=[True, False])
    ranked['sector_rank'] = ranked.groupby('sector').cumcount() + 1
    top = ranked[ranked['sector_rank'] == 1].copy()
    
    # Return with key metrics
    return top[[
        'symbol', 'sector', 'final_score',
        'smart_money_score', 'quality_score', 'momentum_score', 'risk_score',
        'return_12m_%', 'return_3m_%', 'volatility_%', 'risk_adj_return'
    ]]
