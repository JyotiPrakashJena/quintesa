import pandas as pd
import yfinance as yf

METADATA = {
    "id": "regime_momentum",
    "name": "Regime-Filtered Momentum",
    "description": (
        "Same momentum rank as the base strategy but with a market regime filter: "
        "only picks stocks when NIFTY50 is above its 200-day moving average (bull market). "
        "Returns an empty DataFrame when the market is in a downtrend — no new buys, existing positions held or sold normally."
    ),
    "factors": ["Market Regime (NIFTY 200-DMA)", "12M Return", "3M Return", "Risk-Adjusted Return"],
    "weights": {"12M Return": "40%", "3M Return": "20%", "Risk-Adjusted": "40%"},
}


def _nifty_is_bullish(ref_date: str = None, nifty_hist: pd.DataFrame = None) -> bool:
    try:
        if nifty_hist is not None and not nifty_hist.empty:
            s = nifty_hist.set_index('date')['close']
            if ref_date:
                s = s[s.index <= ref_date]
        else:
            hist = yf.Ticker("^NSEI").history(period="300d")
            if hist.empty or len(hist) < 200:
                return True
            try:
                hist = hist.tz_localize(None)
            except TypeError:
                hist = hist.tz_convert(None)
            s = hist['Close']
        if len(s) < 200:
            return True
        return float(s.iloc[-1]) > float(s.tail(200).mean())
    except Exception:
        return True


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    if not _nifty_is_bullish(ref_date, nifty_hist):
        return pd.DataFrame(columns=df.columns)

    d = df.copy()
    d['rank_12m'] = d['return_12m_%'].rank(pct=True) * 100
    d['rank_3m'] = d['return_3m_%'].rank(pct=True) * 100
    d['rank_risk_adj'] = d['risk_adj_return'].rank(pct=True) * 100
    d['quality_score'] = (
        (d['rank_12m'] * 0.40) +
        (d['rank_3m'] * 0.20) +
        (d['rank_risk_adj'] * 0.40)
    ).round(2)

    ranked = d.sort_values(['sector', 'quality_score'], ascending=[True, False])
    ranked['sector_rank'] = ranked.groupby('sector').cumcount() + 1
    top = ranked[ranked['sector_rank'] == 1].copy()
    return top[['symbol', 'sector', 'quality_score', 'return_12m_%', 'return_3m_%', 'volatility_%', 'risk_adj_return']]
