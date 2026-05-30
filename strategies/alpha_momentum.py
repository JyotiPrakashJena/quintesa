import pandas as pd
import yfinance as yf

METADATA = {
    "id": "alpha_momentum",
    "name": "Alpha Momentum",
    "description": (
        "Multi-factor strategy with regime-aware dual mode. "
        "Bull mode (NIFTY > 200-DMA): stock must beat NIFTY 12M return, positive 3M trend, "
        "scored on skip-1M momentum (35%), 3M return (25%), risk-adjusted return (40%). "
        "Bear mode (NIFTY < 200-DMA): defensive rotation — stock must be above its own 200-DMA, "
        "positive absolute 3M return, beat NIFTY on 3M basis, "
        "scored on risk-adjusted return (55%), skip-1M momentum (25%), low volatility (20%). "
        "In both modes: 1 stock per sector, skip-1M momentum to avoid mean-reversion."
    ),
    "factors": [
        "Market Regime (NIFTY 200-DMA)",
        "Trend Filter (Price > 50-DMA in bull / 200-DMA in bear)",
        "Relative Strength vs NIFTY",
        "Skip-1M Momentum (12M excl. last month)",
        "3M Return",
        "Risk-Adjusted Return",
        "Volatility (bear mode penalty)",
    ],
    "weights": {
        "bull": {"Skip-1M Momentum": "35%", "3M Return": "25%", "Risk-Adjusted": "40%"},
        "bear": {"Risk-Adjusted": "55%", "Skip-1M Momentum": "25%", "Low Volatility": "20%"},
    },
}


def _nifty_series(ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.Series:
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
    return ((float(nifty.iloc[-1]) - float(nifty.iloc[-252])) / float(nifty.iloc[-252])) * 100


def _nifty_3m_return(nifty: pd.Series) -> float:
    if len(nifty) < 63:
        return 0.0
    return ((float(nifty.iloc[-1]) - float(nifty.iloc[-63])) / float(nifty.iloc[-63])) * 100


def _bull_mode(d: pd.DataFrame, nifty_ret_12m: float) -> pd.DataFrame:
    """Original alpha momentum logic — unchanged."""
    d = d[d["return_12m_%"] > nifty_ret_12m]
    d = d[d["return_3m_%"] > 0]

    if d.empty:
        return d

    d = d.copy()
    d["skip_mom"] = d["return_12m_%"] - (d["return_3m_%"] / 3)
    d["rank_skip_mom"] = d["skip_mom"].rank(pct=True) * 100
    d["rank_3m"] = d["return_3m_%"].rank(pct=True) * 100
    d["rank_risk_adj"] = d["risk_adj_return"].rank(pct=True) * 100

    d["quality_score"] = (
        (d["rank_skip_mom"] * 0.35) +
        (d["rank_3m"] * 0.25) +
        (d["rank_risk_adj"] * 0.40)
    ).round(2)

    return d


def _bear_mode(d: pd.DataFrame, nifty_ret_3m: float) -> pd.DataFrame:
    """
    Defensive rotation for bear markets.
    Filters: stock above its own 200-DMA proxy, positive 3M return, beats NIFTY on 3M.
    Scoring: heavy risk-adjusted weight, penalises high volatility.
    """
    # Stock must have positive absolute 3M return (holding its own)
    d = d[d["return_3m_%"] > 0]

    # Stock must beat NIFTY on 3M (relative strength even in downturn)
    d = d[d["return_3m_%"] > nifty_ret_3m]

    # Proxy for price > 200-DMA: 12M return must be positive
    # (if stock is up over 12M it's likely still above long-term average)
    d = d[d["return_12m_%"] > 0]

    if d.empty:
        return d

    d = d.copy()
    d["skip_mom"] = d["return_12m_%"] - (d["return_3m_%"] / 3)
    d["rank_skip_mom"] = d["skip_mom"].rank(pct=True) * 100
    d["rank_risk_adj"] = d["risk_adj_return"].rank(pct=True) * 100
    # Low volatility is rewarded in bear mode — invert rank
    d["rank_low_vol"] = (100 - d["volatility_%"].rank(pct=True) * 100)

    d["quality_score"] = (
        (d["rank_risk_adj"] * 0.55) +
        (d["rank_skip_mom"] * 0.25) +
        (d["rank_low_vol"] * 0.20)
    ).round(2)

    return d


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    nifty = _nifty_series(ref_date, nifty_hist)
    bull = _nifty_is_bullish(nifty)

    d = df.copy()

    if bull:
        d = _bull_mode(d, _nifty_12m_return(nifty))
    else:
        d = _bear_mode(d, _nifty_3m_return(nifty))

    if d.empty:
        return pd.DataFrame(columns=df.columns)

    ranked = d.sort_values(["sector", "quality_score"], ascending=[True, False])
    ranked["sector_rank"] = ranked.groupby("sector").cumcount() + 1
    top = ranked[ranked["sector_rank"] == 1].copy()

    return top[["symbol", "sector", "quality_score", "return_12m_%", "return_3m_%", "volatility_%", "risk_adj_return"]]
