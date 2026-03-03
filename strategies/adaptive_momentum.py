import pandas as pd
import yfinance as yf

METADATA = {
    "id": "adaptive_momentum",
    "name": "Adaptive Momentum",
    "description": (
        "Hybrid strategy that shifts gears based on market regime every month. "
        "BULL (NIFTY > 200DMA and 3M NIFTY > 0): wide net across all 11 sectors, "
        "momentum_rank-style scoring, swap threshold 10pts. "
        "CAUTION (NIFTY > 200DMA but 3M NIFTY < 0): only stocks beating NIFTY 12M return, "
        "positive 3M, sector avg 3M must be positive, high-vol stocks penalised, "
        "skip-1M scoring, swap threshold 5pts. "
        "BEAR (NIFTY < 200DMA): no new buys, existing positions held."
    ),
    "factors": [
        "Market Regime (NIFTY 200-DMA)",
        "NIFTY 3M Trend (gear selector)",
        "Relative Strength vs NIFTY (CAUTION only)",
        "Sector Momentum Gate (CAUTION only)",
        "Skip-1M Momentum",
        "3M Return",
        "Risk-Adjusted Return",
        "Volatility Penalty (CAUTION only)",
    ],
    "weights": {
        "BULL — 12M Return": "40%", "BULL — 3M Return": "20%", "BULL — Risk-Adjusted": "40%",
        "CAUTION — Skip-1M": "35%", "CAUTION — 3M Return": "25%", "CAUTION — Risk-Adjusted": "40%",
    },
    "swap_threshold": 10,   # overridden dynamically per regime inside pick_top_candidates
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
    """Returns 'BULL', 'CAUTION', or 'BEAR'."""
    if len(nifty) < 200:
        return "BULL"
    current = float(nifty.iloc[-1])
    ma200 = float(nifty.tail(200).mean())
    if current < ma200:
        return "BEAR"
    # 3M trend: ~63 trading days
    p3m = float(nifty.iloc[-min(63, len(nifty))])
    return "BULL" if current > p3m else "CAUTION"


def _nifty_12m_return(nifty: pd.Series) -> float:
    if len(nifty) < 252:
        return 0.0
    return (float(nifty.iloc[-1]) - float(nifty.iloc[-252])) / float(nifty.iloc[-252]) * 100


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    nifty = _nifty_series(ref_date, nifty_hist)
    regime = _detect_regime(nifty)

    # Update swap_threshold in METADATA so backtester picks it up
    METADATA['swap_threshold'] = 5 if regime == "CAUTION" else 10

    if regime == "BEAR":
        return pd.DataFrame(columns=df.columns)

    d = df.copy()

    if regime == "CAUTION":
        nifty_ret = _nifty_12m_return(nifty)

        # Filter 1: must outperform NIFTY on 12M
        d = d[d["return_12m_%"] > nifty_ret]
        # Filter 2: positive 3M (still moving up)
        d = d[d["return_3m_%"] > 0]
        if d.empty:
            return pd.DataFrame(columns=df.columns)

        # Filter 3: sector momentum gate — drop sectors where avg 3M is negative
        sector_3m = d.groupby("sector")["return_3m_%"].mean()
        healthy_sectors = sector_3m[sector_3m > 0].index
        d = d[d["sector"].isin(healthy_sectors)]
        if d.empty:
            return pd.DataFrame(columns=df.columns)

        # Skip-1M proxy: 12M return minus (3M/3) to approximate last-month exclusion
        d["skip_mom"] = d["return_12m_%"] - (d["return_3m_%"] / 3)
        d["rank_skip_mom"]  = d["skip_mom"].rank(pct=True) * 100
        d["rank_3m"]        = d["return_3m_%"].rank(pct=True) * 100
        d["rank_risk_adj"]  = d["risk_adj_return"].rank(pct=True) * 100
        # Volatility penalty: high-vol stocks get penalised in choppy market
        d["rank_vol_pct"]   = d["volatility_%"].rank(pct=True)
        d["quality_score"]  = (
            (d["rank_skip_mom"] * 0.35) +
            (d["rank_3m"]       * 0.25) +
            (d["rank_risk_adj"] * 0.40)
        ) * (1 - 0.2 * d["rank_vol_pct"])
        d["quality_score"]  = d["quality_score"].round(2)

    else:  # BULL
        d["rank_12m"]      = d["return_12m_%"].rank(pct=True) * 100
        d["rank_3m"]       = d["return_3m_%"].rank(pct=True) * 100
        d["rank_risk_adj"] = d["risk_adj_return"].rank(pct=True) * 100
        d["quality_score"] = (
            (d["rank_12m"]      * 0.40) +
            (d["rank_3m"]       * 0.20) +
            (d["rank_risk_adj"] * 0.40)
        ).round(2)

    ranked = d.sort_values(["sector", "quality_score"], ascending=[True, False])
    ranked["sector_rank"] = ranked.groupby("sector").cumcount() + 1
    top = ranked[ranked["sector_rank"] == 1].copy()
    return top[["symbol", "sector", "quality_score", "return_12m_%", "return_3m_%", "volatility_%", "risk_adj_return"]]
