import pandas as pd
import yfinance as yf

METADATA = {
    "id": "alpha_momentum",
    "name": "Alpha Momentum",
    "description": (
        "Two-regime strategy. "
        "Bull (NIFTY >= 200-DMA): momentum — beat NIFTY 12M, positive 3M, "
        "scored on skip-1M(35%) + 3M(25%) + risk-adj(40%). "
        "Downtrend (NIFTY < 200-DMA): dual-pool selection — "
        "Pool A (defensive): beats NIFTY on 3M & 12M, low volatility leaders. "
        "Pool B (accumulation): strong 12M (beats NIFTY, top-50th pct), recent 3M dip (-30% to 0%), buy-low setup. "
        "Both pools scored together on risk-adj(50%) + 12M-strength(30%) + low-vol(20%). "
        "Best score per sector wins — strategy naturally picks defensive OR dip stock depending on opportunity. "
        "All modes: 1 stock per sector."
    ),
    "factors": [
        "Market Regime (NIFTY vs 200-DMA)",
        "Relative Strength vs NIFTY (12M)",
        "3M Dip Filter (accumulation pool)",
        "Skip-1M Momentum",
        "Risk-Adjusted Return",
        "12M Strength",
        "Low Volatility",
    ],
    "weights": {
        "bull":       {"Skip-1M Momentum": "35%", "3M Return": "25%", "Risk-Adjusted": "40%"},
        "downtrend":  {"Risk-Adjusted": "50%", "12M Strength": "30%", "Low Volatility": "20%"},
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


def _nifty_is_bullish(nifty: pd.Series) -> bool:
    if len(nifty) < 200:
        return True
    return float(nifty.iloc[-1]) >= float(nifty.tail(200).mean())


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


def _downtrend_mode(d: pd.DataFrame, nifty_ret_12m: float, nifty_ret_3m: float) -> pd.DataFrame:
    if d.empty or "return_12m_%" not in d.columns:
        return pd.DataFrame()
    """
    Dual-pool downtrend selection — activates whenever NIFTY is below its 200-DMA.

    Pool A — Defensive leaders:
      Stocks beating NIFTY on both 12M and 3M. These are holding up while
      the market falls — sector rotation into safety.

    Pool B — Accumulation dip:
      Stocks with strong 12M fundamentals (beat NIFTY 12M, top-50th pct of universe)
      but recently dipped 3M between -30% and 0%. These are quality stocks
      temporarily beaten down — the "buy low" opportunity.

    Both pools are merged and scored identically:
      risk-adj(50%) + 12M-strength(30%) + low-vol(20%)

    The best-scoring stock per sector wins — strategy naturally selects
    whichever opportunity is stronger: defensive hold or dip accumulation.
    """
    median_12m = d["return_12m_%"].median()

    # Pool A: defensive — beat NIFTY on both timeframes
    pool_a = d[(d["return_12m_%"] > nifty_ret_12m) & (d["return_3m_%"] > nifty_ret_3m)].copy()
    pool_a["pool"] = "defensive"

    # Pool B: accumulation — strong 12M but recent dip
    pool_b = d[
        (d["return_12m_%"] > nifty_ret_12m) &          # fundamental strength intact
        (d["return_12m_%"] >= median_12m) &             # top half of universe — not a weak stock
        (d["return_3m_%"] >= -30) &                     # not a free-fall
        (d["return_3m_%"] < 0)                          # actually dipped — the buy-low condition
    ].copy()
    pool_b["pool"] = "accumulation"

    combined = pd.concat([pool_a, pool_b], ignore_index=True).drop_duplicates(subset="symbol")

    if combined.empty:
        # Fallback: take top half by 12M return — always produces candidates
        combined = d[d["return_12m_%"] >= d["return_12m_%"].median()].copy()
        combined["pool"] = "fallback"
        if combined.empty:
            return combined

    combined["rank_12m_strength"] = combined["return_12m_%"].rank(pct=True) * 100
    combined["rank_risk_adj"]     = combined["risk_adj_return"].rank(pct=True) * 100
    combined["rank_low_vol"]      = 100 - combined["volatility_%"].rank(pct=True) * 100

    combined["quality_score"] = (
        (combined["rank_risk_adj"]     * 0.50) +
        (combined["rank_12m_strength"] * 0.30) +
        (combined["rank_low_vol"]      * 0.20)
    ).round(2)

    return combined


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    nifty = _nifty_series(ref_date, nifty_hist)
    bull  = _nifty_is_bullish(nifty)

    d = df.copy()

    if bull:
        d = _bull_mode(d, _nifty_12m_return(nifty))
    else:
        d = _downtrend_mode(d, _nifty_12m_return(nifty), _nifty_3m_return(nifty))

    if d.empty:
        return pd.DataFrame()

    ranked = d.sort_values(["sector", "quality_score"], ascending=[True, False])
    ranked["sector_rank"] = ranked.groupby("sector").cumcount() + 1
    top = ranked[ranked["sector_rank"] == 1].copy()

    return top[["symbol", "sector", "quality_score", "return_12m_%", "return_3m_%", "volatility_%", "risk_adj_return"]]
