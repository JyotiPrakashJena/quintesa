import pandas as pd
import yfinance as yf
from backend.database import get_connection

METADATA = {
    "id": "adaptive_momentum_sl",
    "name": "Adaptive Momentum with Stop Loss",
    "description": (
        "Enhanced adaptive momentum with 15% stop-loss protection. "
        "At rotation, sells any position down >15% from entry, even if it's still top candidate. "
        "BULL (NIFTY > 200DMA, 3M > -3%): RS filter + skip-1M scoring. "
        "CAUTION (NIFTY > 200DMA, 3M <= -3%): sector must beat NIFTY 12M, vol penalty, 5pt swap. "
        "BEAR (NIFTY < 200DMA): no new buys."
    ),
    "factors": [
        "15% Stop Loss (enforced at rotation)",
        "Market Regime (NIFTY 200-DMA)",
        "NIFTY 3M Trend",
        "Relative Strength vs NIFTY",
        "Skip-1M Momentum",
        "3M Return",
        "Risk-Adjusted Return",
    ],
    "weights": {
        "Skip-1M Momentum": "35%", "3M Return": "25%", "Risk-Adjusted": "40%",
    },
    "swap_threshold": 10,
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
    if len(nifty) < 200:
        return "BULL"
    current = float(nifty.iloc[-1])
    ma200   = float(nifty.tail(200).mean())
    if current < ma200:
        return "BEAR"
    p3m    = float(nifty.iloc[-min(63, len(nifty))])
    nifty_3m_ret = (current - p3m) / p3m * 100
    return "CAUTION" if nifty_3m_ret <= -3.0 else "BULL"


def _nifty_12m_return(nifty: pd.Series) -> float:
    if len(nifty) < 252:
        return 0.0
    return (float(nifty.iloc[-1]) - float(nifty.iloc[-252])) / float(nifty.iloc[-252]) * 100


def _score(d: pd.DataFrame) -> pd.DataFrame:
    d["skip_mom"]      = d["return_12m_%"] - (d["return_3m_%"] / 3)
    d["rank_skip_mom"] = d["skip_mom"].rank(pct=True) * 100
    d["rank_3m"]       = d["return_3m_%"].rank(pct=True) * 100
    d["rank_risk_adj"] = d["risk_adj_return"].rank(pct=True) * 100
    d["quality_score"] = (
        (d["rank_skip_mom"] * 0.35) +
        (d["rank_3m"]       * 0.25) +
        (d["rank_risk_adj"] * 0.40)
    ).round(2)
    return d


def _get_stop_loss_violations(ref_date: str = None) -> set:
    """Check holdings for 15% stop-loss violations"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT symbol, avg_price FROM holdings WHERE status = 'Active'")
        holdings = cursor.fetchall()
        
        if not holdings:
            conn.close()
            return set()
        
        if not ref_date:
            cursor.execute("SELECT MAX(date) FROM prices")
            result = cursor.fetchone()
            latest_date = result[0] if result else None
        else:
            latest_date = ref_date
        
        if not latest_date:
            conn.close()
            return set()
        
        violations = set()
        for symbol, entry_price in holdings:
            cursor.execute(
                "SELECT close FROM prices WHERE symbol = ? AND date <= ? ORDER BY date DESC LIMIT 1",
                (symbol, latest_date)
            )
            result = cursor.fetchone()
            if result:
                current_price = result[0]
                loss_pct = ((current_price - entry_price) / entry_price) * 100
                if loss_pct <= -15.0:
                    violations.add(symbol)
        
        conn.close()
        return violations
    except Exception:
        return set()


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    nifty  = _nifty_series(ref_date, nifty_hist)
    regime = _detect_regime(nifty)

    METADATA['swap_threshold'] = 5 if regime == "CAUTION" else 10

    if regime == "BEAR":
        return pd.DataFrame(columns=df.columns)

    nifty_ret = _nifty_12m_return(nifty)
    d = df.copy()

    d = d[d["return_12m_%"] > nifty_ret]
    d = d[d["return_3m_%"] > 0]
    if d.empty:
        return pd.DataFrame(columns=df.columns)

    if regime == "CAUTION":
        sector_12m = d.groupby("sector")["return_12m_%"].mean()
        strong_sectors = sector_12m[sector_12m > nifty_ret].index
        d = d[d["sector"].isin(strong_sectors)]
        if d.empty:
            return pd.DataFrame(columns=df.columns)

    d = _score(d)

    if regime == "CAUTION":
        d["rank_vol_pct"]  = d["volatility_%"].rank(pct=True)
        d["quality_score"] = (d["quality_score"] * (1 - 0.1 * d["rank_vol_pct"])).round(2)

    # Apply stop-loss filter: exclude stocks with >15% loss
    stop_loss_violations = _get_stop_loss_violations(ref_date)
    if stop_loss_violations:
        d = d[~d["symbol"].isin(stop_loss_violations)]

    ranked = d.sort_values(["sector", "quality_score"], ascending=[True, False])
    ranked["sector_rank"] = ranked.groupby("sector").cumcount() + 1
    top = ranked[ranked["sector_rank"] == 1].copy()
    return top[["symbol", "sector", "quality_score", "return_12m_%", "return_3m_%", "volatility_%", "risk_adj_return"]]
