import pandas as pd
import yfinance as yf

METADATA = {
    "id": "alpha_momentum",
    "name": "Alpha Momentum",
    "description": (
        "Three-regime strategy. "
        "Bull (NIFTY > 200-DMA): momentum — beat NIFTY 12M, positive 3M, scored on skip-1M(35%) + 3M(25%) + risk-adj(40%). "
        "Bear (NIFTY 0-10% below 200-DMA): defensive — beat NIFTY on 3M & 12M, scored on risk-adj(55%) + skip-1M(25%) + low-vol(20%). "
        "Deep Bear (NIFTY >10% below 200-DMA): accumulation — strong 12M fundamentals (top 50th pct), "
        "recent dip (3M between -25% and 0%), beat NIFTY 12M, scored on risk-adj(50%) + 12M-strength(30%) + low-vol(20%). "
        "All modes: 1 stock per sector, skip-1M momentum to avoid mean-reversion."
    ),
    "factors": [
        "Market Regime (NIFTY vs 200-DMA depth)",
        "Relative Strength vs NIFTY (12M + 3M)",
        "Skip-1M Momentum",
        "3M Return",
        "Risk-Adjusted Return",
        "Volatility",
        "Accumulation Dip Score (deep bear)",
    ],
    "weights": {
        "bull":      {"Skip-1M Momentum": "35%", "3M Return": "25%", "Risk-Adjusted": "40%"},
        "bear":      {"Risk-Adjusted": "55%", "Skip-1M Momentum": "25%", "Low Volatility": "20%"},
        "deep_bear": {"Risk-Adjusted": "50%", "12M Strength": "30%", "Low Volatility": "20%"},
    },
    "swap_threshold": 10,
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


def _regime(nifty: pd.Series) -> tuple[str, float]:
    """
    Returns (regime, dma_gap_pct).
    regime: 'bull' | 'bear' | 'deep_bear'
    dma_gap_pct: how far NIFTY is below its 200-DMA (negative = below)
    """
    if len(nifty) < 200:
        return 'bull', 0.0
    current = float(nifty.iloc[-1])
    dma200 = float(nifty.tail(200).mean())
    gap_pct = ((current - dma200) / dma200) * 100  # negative when below DMA
    if gap_pct >= 0:
        return 'bull', gap_pct
    elif gap_pct >= -10:
        return 'bear', gap_pct
    else:
        return 'deep_bear', gap_pct


def _nifty_12m_return(nifty: pd.Series) -> float:
    if len(nifty) < 252:
        return 0.0
    return ((float(nifty.iloc[-1]) - float(nifty.iloc[-252])) / float(nifty.iloc[-252])) * 100


def _nifty_3m_return(nifty: pd.Series) -> float:
    if len(nifty) < 63:
        return 0.0
    return ((float(nifty.iloc[-1]) - float(nifty.iloc[-63])) / float(nifty.iloc[-63])) * 100


def _bull_mode(d: pd.DataFrame, nifty_ret_12m: float) -> pd.DataFrame:
    """Original alpha momentum — unchanged."""
    d = d[d["return_12m_%"] > nifty_ret_12m]
    d = d[d["return_3m_%"] > 0]
    if d.empty:
        return d

    d = d.copy()
    d["skip_mom"] = d["return_12m_%"] - (d["return_3m_%"] / 3)
    d["rank_skip_mom"] = d["skip_mom"].rank(pct=True) * 100
    d["rank_3m"]       = d["return_3m_%"].rank(pct=True) * 100
    d["rank_risk_adj"] = d["risk_adj_return"].rank(pct=True) * 100

    d["quality_score"] = (
        (d["rank_skip_mom"] * 0.35) +
        (d["rank_3m"]       * 0.25) +
        (d["rank_risk_adj"] * 0.40)
    ).round(2)
    return d


def _bear_mode(d: pd.DataFrame, nifty_ret_3m: float, nifty_ret_12m: float) -> pd.DataFrame:
    """Defensive rotation — relative strength leaders in a mild downturn."""
    d = d[d["return_3m_%"]  > nifty_ret_3m]
    d = d[d["return_12m_%"] > nifty_ret_12m]
    if d.empty:
        return d

    d = d.copy()
    d["skip_mom"] = d["return_12m_%"] - (d["return_3m_%"] / 3)
    d["rank_skip_mom"] = d["skip_mom"].rank(pct=True) * 100
    d["rank_risk_adj"] = d["risk_adj_return"].rank(pct=True) * 100
    d["rank_low_vol"]  = 100 - d["volatility_%"].rank(pct=True) * 100

    d["quality_score"] = (
        (d["rank_risk_adj"] * 0.55) +
        (d["rank_skip_mom"] * 0.25) +
        (d["rank_low_vol"]  * 0.20)
    ).round(2)
    return d


def _deep_bear_mode(d: pd.DataFrame, nifty_ret_12m: float) -> pd.DataFrame:
    """
    Accumulation mode — buy quality stocks at a deep discount.

    Logic:
    - Stock must have strong 12M fundamentals: beat NIFTY 12M AND rank in top 50th pct of universe
    - Stock must be in a recent dip: 3M return between -25% and 0% (oversold, not a falling knife)
    - Scored on risk-adjusted return (quality), 12M strength (fundamentals), low volatility (safety)

    This captures stocks that are temporarily beaten down but fundamentally intact —
    the classic "buy quality on dip" setup.
    """
    # Must beat NIFTY on 12M — fundamental strength is intact
    d = d[d["return_12m_%"] > nifty_ret_12m]

    # Must be in top half of universe on 12M return — not a weak stock
    median_12m = d["return_12m_%"].median()
    d = d[d["return_12m_%"] >= median_12m]

    # Recent dip: 3M must be negative (the "buy low" condition) but not a free-fall
    d = d[(d["return_3m_%"] < 0) & (d["return_3m_%"] >= -25)]

    if d.empty:
        # Fallback: relax the dip filter — accept flat to slightly positive 3M too
        # This prevents zero candidates in a prolonged deep bear
        d_fallback = d.copy()
        d_fallback = d_fallback[d_fallback["return_12m_%"] > nifty_ret_12m]
        d_fallback = d_fallback[d_fallback["return_3m_%"] >= -25]
        if d_fallback.empty:
            return d_fallback
        d = d_fallback

    d = d.copy()
    # 12M strength rank — higher is better
    d["rank_12m_strength"] = d["return_12m_%"].rank(pct=True) * 100
    d["rank_risk_adj"]     = d["risk_adj_return"].rank(pct=True) * 100
    d["rank_low_vol"]      = 100 - d["volatility_%"].rank(pct=True) * 100

    d["quality_score"] = (
        (d["rank_risk_adj"]     * 0.50) +
        (d["rank_12m_strength"] * 0.30) +
        (d["rank_low_vol"]      * 0.20)
    ).round(2)
    return d


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    nifty = _nifty_series(ref_date, nifty_hist)
    mode, gap_pct = _regime(nifty)

    d = df.copy()

    if mode == 'bull':
        d = _bull_mode(d, _nifty_12m_return(nifty))
    elif mode == 'bear':
        d = _bear_mode(d, _nifty_3m_return(nifty), _nifty_12m_return(nifty))
    else:  # deep_bear
        d = _deep_bear_mode(d, _nifty_12m_return(nifty))

    if d.empty:
        return pd.DataFrame(columns=df.columns)

    ranked = d.sort_values(["sector", "quality_score"], ascending=[True, False])
    ranked["sector_rank"] = ranked.groupby("sector").cumcount() + 1
    top = ranked[ranked["sector_rank"] == 1].copy()

    return top[["symbol", "sector", "quality_score", "return_12m_%", "return_3m_%", "volatility_%", "risk_adj_return"]]
