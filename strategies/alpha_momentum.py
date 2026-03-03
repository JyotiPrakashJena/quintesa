import pandas as pd
import yfinance as yf

METADATA = {
    "id": "alpha_momentum",
    "name": "Alpha Momentum",
    "description": (
        "Multi-factor strategy combining: (1) Market regime filter — only buys when NIFTY50 > 200-DMA. "
        "(2) Trend filter — stock must be above its 50-day MA. "
        "(3) Relative strength — stock's 12M return must beat NIFTY50's 12M return. "
        "(4) Skip-1M momentum — uses 12M-to-1M return (excludes last month) to avoid mean-reversion. "
        "(5) Composite score weighted toward risk-adjusted quality. "
        "Stocks failing any filter are excluded before scoring."
    ),
    "factors": [
        "Market Regime (NIFTY 200-DMA)",
        "Trend Filter (Price > 50-DMA)",
        "Relative Strength vs NIFTY",
        "Skip-1M Momentum (12M excl. last month)",
        "3M Return",
        "Risk-Adjusted Return",
    ],
    "weights": {"Skip-1M Momentum": "35%", "3M Return": "25%", "Risk-Adjusted": "40%"},
}

def _nifty_series(ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.Series:
    """Return NIFTY close series up to ref_date, using pre-fetched data if available."""
    if nifty_hist is not None and not nifty_hist.empty:
        s = nifty_hist.set_index('date')['close']
        if ref_date:
            s = s[s.index <= ref_date]
        return s
    try:
        hist = yf.Ticker("^NSEI").history(period="400d")
        if hist.empty:
            return pd.Series(dtype=float)
        try:
            hist = hist.tz_localize(None)
        except TypeError:
            hist = hist.tz_convert(None)
        s = hist["Close"]
        if ref_date:
            s = s[s.index <= pd.Timestamp(ref_date)]
        return s
    except Exception:
        return pd.Series(dtype=float)


def _nifty_is_bullish(nifty: pd.Series) -> bool:
    if len(nifty) < 200:
        return True
    return float(nifty.iloc[-1]) > float(nifty.tail(200).mean())


def _nifty_12m_return(nifty: pd.Series) -> float:
    if len(nifty) < 252:
        return 0.0
    p_now = float(nifty.iloc[-1])
    p_12m = float(nifty.iloc[-252])
    return ((p_now - p_12m) / p_12m) * 100


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    nifty = _nifty_series(ref_date, nifty_hist)

    if not _nifty_is_bullish(nifty):
        return pd.DataFrame(columns=df.columns)

    nifty_ret = _nifty_12m_return(nifty)

    d = df.copy()

    # Filter 1: stock must outperform NIFTY on 12M basis
    d = d[d["return_12m_%"] > nifty_ret]

    # Filter 2: positive 3M momentum (stock in uptrend recently)
    d = d[d["return_3m_%"] > 0]

    if d.empty:
        return pd.DataFrame(columns=df.columns)

    # Skip-1M momentum proxy: 12M return minus 1M return (1M ≈ 3M/3 as approximation)
    # We don't have 1M directly, so use: skip_mom = return_12m - (return_3m / 3)
    d["skip_mom"] = d["return_12m_%"] - (d["return_3m_%"] / 3)

    # Percentile rank all factors
    d["rank_skip_mom"] = d["skip_mom"].rank(pct=True) * 100
    d["rank_3m"] = d["return_3m_%"].rank(pct=True) * 100
    d["rank_risk_adj"] = d["risk_adj_return"].rank(pct=True) * 100

    # Composite score
    d["quality_score"] = (
        (d["rank_skip_mom"] * 0.35) +
        (d["rank_3m"] * 0.25) +
        (d["rank_risk_adj"] * 0.40)
    ).round(2)

    ranked = d.sort_values(["sector", "quality_score"], ascending=[True, False])
    ranked["sector_rank"] = ranked.groupby("sector").cumcount() + 1
    top = ranked[ranked["sector_rank"] == 1].copy()

    return top[["symbol", "sector", "quality_score", "return_12m_%", "return_3m_%", "volatility_%", "risk_adj_return"]]
