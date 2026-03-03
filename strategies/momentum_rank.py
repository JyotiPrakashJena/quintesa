import pandas as pd

METADATA = {
    "id": "momentum_rank",
    "name": "Momentum Rank",
    "description": "Picks the top stock per sector using a composite percentile score: 12M return (40%) + 3M return (20%) + Risk-Adjusted return (40%). Favours stocks with strong long-term momentum, recent acceleration, and low volatility.",
    "factors": ["12M Return", "3M Return", "Risk-Adjusted Return (Sharpe-like)"],
    "weights": {"12M Return": "40%", "3M Return": "20%", "Risk-Adjusted": "40%"},
}


def pick_top_candidates(df: pd.DataFrame, ref_date: str = None, nifty_hist: pd.DataFrame = None) -> pd.DataFrame:
    """
    df must have columns: symbol, sector, return_12m_%, return_3m_%, risk_adj_return
    Returns one row per sector — the top ranked stock.
    """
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
