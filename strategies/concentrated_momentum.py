import pandas as pd
import yfinance as yf

METADATA = {
    "id": "concentrated_momentum",
    "name": "Concentrated Momentum",
    "description": (
        "High-conviction strategy. Regime filter blocks buys in bear markets. "
        "Only stocks with 12M return > 8% qualify. "
        "Ranks all 11 sectors by avg momentum — trades only the top 5. "
        "Picks the best 2 stocks per sector (max 10 positions). "
        "Concentrates capital where the market is actually moving."
    ),
    "factors": [
        "Market Regime (NIFTY 200-DMA)",
        "Absolute Momentum (12M > 8%)",
        "Top-5 Sector Filter (by avg momentum score)",
        "Momentum Consistency (3M/12M ratio)",
        "Top-2 per Sector",
        "Risk-Adjusted Quality Score",
    ],
    "weights": {
        "12M Return": "30%",
        "3M Return": "25%",
        "Risk-Adjusted": "30%",
        "Momentum Consistency": "15%",
    },
}

TOP_SECTORS = 5
TOP_PER_SECTOR = 2
ABSOLUTE_MOMENTUM_MIN = 8.0   # stock must have >8% 12M return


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


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    nifty = _nifty_series(ref_date, nifty_hist)

    # Regime filter
    if not _nifty_is_bullish(nifty):
        return pd.DataFrame(columns=df.columns)

    d = df.copy()

    # Absolute momentum: must have meaningful positive 12M return
    d = d[d["return_12m_%"] > ABSOLUTE_MOMENTUM_MIN]
    if d.empty:
        return pd.DataFrame(columns=df.columns)

    # Score: weighted composite of momentum + risk-adjusted quality
    d["rank_12m"]      = d["return_12m_%"].rank(pct=True) * 100
    d["rank_3m"]       = d["return_3m_%"].rank(pct=True) * 100
    d["rank_risk_adj"] = d["risk_adj_return"].rank(pct=True) * 100

    # Momentum consistency: stocks with both strong 12M AND strong 3M get bonus
    # (avoids stocks that ran hard 9M ago but are now fading)
    d["momentum_consistency"] = d["return_3m_%"] / d["return_12m_%"].replace(0, 1)
    d["rank_consistency"] = d["momentum_consistency"].rank(pct=True) * 100

    d["quality_score"] = (
        (d["rank_12m"]       * 0.30) +
        (d["rank_3m"]        * 0.25) +
        (d["rank_risk_adj"]  * 0.30) +
        (d["rank_consistency"] * 0.15)
    ).round(2)

    # Sector ranking: only trade top N sectors by avg quality score
    sector_scores = d.groupby("sector")["quality_score"].mean().sort_values(ascending=False)
    top_sectors = sector_scores.head(TOP_SECTORS).index.tolist()
    d = d[d["sector"].isin(top_sectors)]
    if d.empty:
        return pd.DataFrame(columns=df.columns)

    # Top N per sector
    ranked = d.sort_values(["sector", "quality_score"], ascending=[True, False])
    ranked["sector_rank"] = ranked.groupby("sector").cumcount() + 1
    top = ranked[ranked["sector_rank"] <= TOP_PER_SECTOR].copy()

    return top[["symbol", "sector", "quality_score", "return_12m_%", "return_3m_%", "volatility_%", "risk_adj_return"]]
