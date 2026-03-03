"""
Quintesa Backtesting Engine
Replays the monthly sector rotation strategy on historical NIFTY500 data.
Isolated from core system — uses its own backtest.db.
"""
import sqlite3
import pandas as pd
import yfinance as yf
from datetime import datetime
from dateutil.relativedelta import relativedelta
from pathlib import Path
from curl_cffi import requests as curl_requests
from config import DATA_DIR, INVESTMENT_PER_STOCK
from logger import get_logger

logger = get_logger(__name__)

BT_DB_PATH = DATA_DIR / "backtest.db"

_session = curl_requests.Session(impersonate='chrome')
_session.verify = False


# ── DB helpers ────────────────────────────────────────────────────────────────

def get_bt_connection():
    return sqlite3.connect(BT_DB_PATH)


def init_bt_db():
    conn = get_bt_connection()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS bt_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_date TEXT,
            end_date TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS bt_monthly_snapshots (
            run_id INTEGER,
            month TEXT,
            symbol TEXT,
            sector TEXT,
            action TEXT,          -- BUY / HOLD / SELL
            buy_price REAL,
            sell_price REAL,
            quantity INTEGER,
            invested REAL,
            realised_pnl REAL,
            PRIMARY KEY (run_id, month, symbol)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS bt_portfolio_state (
            run_id INTEGER,
            month TEXT,
            symbol TEXT,
            sector TEXT,
            quantity INTEGER,
            avg_price REAL,
            invested REAL,
            PRIMARY KEY (run_id, month, symbol)
        )
    """)
    conn.commit()
    conn.close()


# ── Yahoo Finance helpers ─────────────────────────────────────────────────────

def _fetch_history(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Fetch OHLCV from Yahoo Finance for symbol.NS between start and end."""
    try:
        raw = yf.Ticker(f"{symbol}.NS", session=_session).history(start=start, end=end)
        if raw.empty:
            return pd.DataFrame()
        try:
            raw = raw.tz_localize(None)
        except TypeError:
            raw = raw.tz_convert(None)
        df = raw[['Close']].reset_index()
        df.columns = ['date', 'close']
        df['date'] = pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d')
        return df
    except Exception as e:
        logger.debug(f"yf fetch failed {symbol}: {e}")
        return pd.DataFrame()


def _price_on_or_before(prices_df: pd.DataFrame, target_date: str):
    """Return the closing price on or before target_date from a prices DataFrame."""
    sub = prices_df[prices_df['date'] <= target_date]
    return float(sub.iloc[-1]['close']) if not sub.empty else None


# ── Strategy helpers (self-contained, no core DB) ────────────────────────────

def _score_stocks(universe: list[dict], prices_map: dict, ref_date: str) -> pd.DataFrame:
    """
    Given universe list [{symbol, sector}] and a prices_map {symbol: df},
    compute quality scores as of ref_date.
    """
    import math
    from dateutil.relativedelta import relativedelta

    ref_dt = datetime.strptime(ref_date, '%Y-%m-%d')
    start_12m = (ref_dt - relativedelta(months=12)).strftime('%Y-%m-%d')
    start_3m  = (ref_dt - relativedelta(months=3)).strftime('%Y-%m-%d')

    results = []
    for stock in universe:
        sym = stock['symbol']
        sector = stock['sector']
        df = prices_map.get(sym)
        if df is None or df.empty:
            continue

        end_price = _price_on_or_before(df, ref_date)
        if not end_price:
            continue

        # 12m return
        sub12 = df[df['date'] >= start_12m]
        if sub12.empty:
            continue
        p12 = float(sub12.iloc[0]['close'])
        r12 = ((end_price - p12) / p12) * 100

        # 3m return
        sub3 = df[df['date'] >= start_3m]
        if sub3.empty:
            continue
        p3 = float(sub3.iloc[0]['close'])
        r3 = ((end_price - p3) / p3) * 100

        # volatility (annualised)
        sub_vol = df[(df['date'] >= start_12m) & (df['date'] <= ref_date)]
        if len(sub_vol) < 50:
            continue
        rets = sub_vol['close'].pct_change().dropna()
        vol = rets.std() * math.sqrt(252) * 100

        risk_adj = r12 / vol if vol > 0 else 0
        results.append({
            'symbol': sym, 'sector': sector,
            'return_12m_%': round(r12, 2),
            'return_3m_%': round(r3, 2),
            'volatility_%': round(vol, 2),
            'risk_adj_return': round(risk_adj, 2)
        })

    if not results:
        return pd.DataFrame()

    df_r = pd.DataFrame(results)
    df_r['rank_12m']     = df_r['return_12m_%'].rank(pct=True) * 100
    df_r['rank_3m']      = df_r['return_3m_%'].rank(pct=True) * 100
    df_r['rank_risk_adj']= df_r['risk_adj_return'].rank(pct=True) * 100
    df_r['quality_score']= (
        df_r['rank_12m'] * 0.40 +
        df_r['rank_3m']  * 0.20 +
        df_r['rank_risk_adj'] * 0.40
    ).round(2)
    return df_r


def _top_per_sector(scored_df: pd.DataFrame) -> pd.DataFrame:
    if scored_df.empty:
        return pd.DataFrame()
    ranked = scored_df.sort_values(['sector', 'quality_score'], ascending=[True, False])
    ranked['sector_rank'] = ranked.groupby('sector').cumcount() + 1
    return ranked[ranked['sector_rank'] == 1][['symbol', 'sector', 'quality_score',
                                                'return_12m_%', 'return_3m_%',
                                                'volatility_%', 'risk_adj_return']]


# ── Main backtest runner ──────────────────────────────────────────────────────

def run_backtest(start_date: str, end_date: str, fetch_callback=None, simulate_callback=None) -> int:
    """
    Run a full backtest from start_date to end_date (monthly steps).
    Returns run_id.
    """
    init_bt_db()

    # Load universe from core DB (read-only)
    from backend.database import get_connection as core_conn
    conn = core_conn()
    universe = pd.read_sql_query("SELECT symbol, sector FROM universe", conn).to_dict('records')
    conn.close()

    if not universe:
        raise ValueError("Universe is empty. Load NIFTY500 universe first.")

    # Date range: first of each month from start_date to end_date
    start_dt = datetime.strptime(start_date, '%Y-%m-%d')
    end_dt   = datetime.strptime(end_date,   '%Y-%m-%d')

    months = []
    cur = start_dt.replace(day=1)
    while cur <= end_dt:
        months.append(cur)
        cur += relativedelta(months=1)

    if not months:
        raise ValueError("No months in the given date range.")

    # We need data from 13 months before start to end_date
    data_start = (start_dt - relativedelta(months=13)).strftime('%Y-%m-%d')
    data_end   = end_dt.strftime('%Y-%m-%d')

    # Fetch all price data upfront
    if fetch_callback:
        fetch_callback(0, len(universe), "Starting data fetch...")

    prices_map = {}
    for i, stock in enumerate(universe):
        sym = stock['symbol']
        df = _fetch_history(sym, data_start, data_end)
        if not df.empty:
            prices_map[sym] = df
        if fetch_callback:
            fetch_callback(i + 1, len(universe), f"Fetching {sym} ({i+1}/{len(universe)})")

    # Create run record
    bt_conn = get_bt_connection()
    c = bt_conn.cursor()
    c.execute("INSERT INTO bt_runs (start_date, end_date) VALUES (?, ?)", (start_date, end_date))
    run_id = c.lastrowid
    bt_conn.commit()

    # Simulate month by month
    portfolio = {}  # symbol -> {sector, quantity, avg_price, invested}

    for i, month_dt in enumerate(months):
        month_str = month_dt.strftime('%Y-%m-%d')
        ref_date  = month_str

        if simulate_callback:
            simulate_callback(i + 1, len(months), f"Simulating {month_str} ({i+1}/{len(months)})")

        # Score stocks as of this month
        scored = _score_stocks(universe, prices_map, ref_date)
        candidates = _top_per_sector(scored)

        if candidates.empty:
            logger.warning(f"No candidates for {month_str}, skipping")
            continue

        new_symbols = set(candidates['symbol'].tolist())
        old_symbols = set(portfolio.keys())

        to_sell = old_symbols - new_symbols
        to_buy  = new_symbols - old_symbols
        to_hold = old_symbols & new_symbols

        snapshots = []

        # SELL
        for sym in to_sell:
            pos = portfolio[sym]
            sell_price = _price_on_or_before(prices_map.get(sym, pd.DataFrame()), ref_date)
            if sell_price is None:
                sell_price = pos['avg_price']
            realised = (sell_price - pos['avg_price']) * pos['quantity']
            snapshots.append((run_id, month_str, sym, pos['sector'], 'SELL',
                              pos['avg_price'], sell_price, pos['quantity'],
                              pos['invested'], round(realised, 2)))
            del portfolio[sym]

        # BUY
        for sym in to_buy:
            row = candidates[candidates['symbol'] == sym].iloc[0]
            buy_price = _price_on_or_before(prices_map.get(sym, pd.DataFrame()), ref_date)
            if buy_price is None:
                continue
            qty = max(1, int(INVESTMENT_PER_STOCK / buy_price)) if buy_price < INVESTMENT_PER_STOCK else 1
            invested = qty * buy_price
            portfolio[sym] = {
                'sector': row['sector'], 'quantity': qty,
                'avg_price': buy_price, 'invested': invested
            }
            snapshots.append((run_id, month_str, sym, row['sector'], 'BUY',
                              buy_price, None, qty, round(invested, 2), 0.0))

        # HOLD — no new capital, just maintain position
        for sym in to_hold:
            pos = portfolio[sym]
            cur_price = _price_on_or_before(prices_map.get(sym, pd.DataFrame()), ref_date)
            if cur_price is None:
                cur_price = pos['avg_price']
            snapshots.append((run_id, month_str, sym, pos['sector'], 'HOLD',
                              cur_price, None, 0, 0.0, 0.0))

        # Persist snapshots
        c.executemany("""
            INSERT OR REPLACE INTO bt_monthly_snapshots
            (run_id, month, symbol, sector, action, buy_price, sell_price, quantity, invested, realised_pnl)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, snapshots)

        # Persist portfolio state
        state_rows = [
            (run_id, month_str, sym, pos['sector'], pos['quantity'], round(pos['avg_price'], 2), round(pos['invested'], 2))
            for sym, pos in portfolio.items()
        ]
        c.executemany("""
            INSERT OR REPLACE INTO bt_portfolio_state
            (run_id, month, symbol, sector, quantity, avg_price, invested)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, state_rows)

        bt_conn.commit()

    bt_conn.close()
    logger.info(f"Backtest run_id={run_id} complete: {len(months)} months simulated")
    return run_id


# ── Result fetchers ───────────────────────────────────────────────────────────

def get_bt_runs() -> list[dict]:
    init_bt_db()
    conn = get_bt_connection()
    rows = pd.read_sql_query(
        "SELECT id, start_date, end_date, created_at FROM bt_runs ORDER BY id DESC",
        conn
    ).to_dict('records')
    conn.close()
    return rows


def get_bt_summary(run_id: int) -> dict:
    """Return high-level P&L summary for a run."""
    conn = get_bt_connection()

    snaps = pd.read_sql_query(
        "SELECT * FROM bt_monthly_snapshots WHERE run_id = ?", conn, params=(run_id,)
    )
    state = pd.read_sql_query(
        "SELECT * FROM bt_portfolio_state WHERE run_id = ?", conn, params=(run_id,)
    )
    conn.close()

    if snaps.empty:
        return {}

    total_invested = snaps[snaps['action'].isin(['BUY', 'HOLD'])]['invested'].sum()
    total_realised = snaps[snaps['action'] == 'SELL']['realised_pnl'].sum()

    sells = snaps[snaps['action'] == 'SELL']
    wins  = sells[sells['realised_pnl'] > 0]
    losses= sells[sells['realised_pnl'] < 0]

    return {
        'run_id': run_id,
        'total_invested': round(total_invested, 2),
        'total_realised_pnl': round(total_realised, 2),
        'total_trades': len(snaps[snaps['action'] == 'BUY']),
        'total_sells': len(sells),
        'winning_trades': len(wins),
        'losing_trades': len(losses),
        'win_rate_%': round(len(wins) / len(sells) * 100, 1) if len(sells) > 0 else 0,
        'months_simulated': snaps['month'].nunique(),
    }


def get_bt_monthly_pnl(run_id: int) -> pd.DataFrame:
    """Return month-wise cumulative P&L from SELL transactions."""
    conn = get_bt_connection()
    df = pd.read_sql_query(
        "SELECT month, SUM(realised_pnl) as monthly_pnl FROM bt_monthly_snapshots "
        "WHERE run_id = ? AND action = 'SELL' GROUP BY month ORDER BY month",
        conn, params=(run_id,)
    )
    conn.close()
    if df.empty:
        return df
    df['cumulative_pnl'] = df['monthly_pnl'].cumsum()
    return df


def get_bt_snapshots(run_id: int, month: str = None) -> pd.DataFrame:
    conn = get_bt_connection()
    if month:
        df = pd.read_sql_query(
            "SELECT * FROM bt_monthly_snapshots WHERE run_id = ? AND month = ? ORDER BY action, symbol",
            conn, params=(run_id, month)
        )
    else:
        df = pd.read_sql_query(
            "SELECT * FROM bt_monthly_snapshots WHERE run_id = ? ORDER BY month, action, symbol",
            conn, params=(run_id,)
        )
    conn.close()
    return df


def get_bt_portfolio_state(run_id: int, month: str) -> pd.DataFrame:
    conn = get_bt_connection()
    df = pd.read_sql_query(
        "SELECT * FROM bt_portfolio_state WHERE run_id = ? AND month = ? ORDER BY symbol",
        conn, params=(run_id, month)
    )
    conn.close()
    return df


def calculate_bt_vs_nifty(run_id: int) -> dict:
    """
    Compare backtest realised P&L against a parallel NIFTY50 investment.
    For every BUY/HOLD in the backtest, simulate the same ₹ amount invested in NIFTY50 on that date.
    """
    import yfinance as yf

    conn = get_bt_connection()
    run = pd.read_sql_query("SELECT * FROM bt_runs WHERE id = ?", conn, params=(run_id,))
    snaps = pd.read_sql_query(
        "SELECT month, action, invested FROM bt_monthly_snapshots WHERE run_id = ? AND action IN ('BUY','HOLD')",
        conn, params=(run_id,)
    )
    conn.close()

    if run.empty or snaps.empty:
        return {}

    start_date = run.iloc[0]['start_date']
    end_date   = run.iloc[0]['end_date']

    try:
        nifty = yf.Ticker("^NSEI", session=_session)
        end_dt_plus1 = (datetime.strptime(end_date, '%Y-%m-%d') + relativedelta(days=1)).strftime('%Y-%m-%d')
        raw_nifty = nifty.history(start=start_date, end=end_dt_plus1)
        if raw_nifty.empty:
            return {}
        try:
            raw_nifty = raw_nifty.tz_localize(None)
        except TypeError:
            raw_nifty = raw_nifty.tz_convert(None)
        hist = raw_nifty['Close']
        hist.index = pd.to_datetime(hist.index).strftime('%Y-%m-%d')
    except Exception as e:
        logger.error(f"NIFTY50 fetch failed: {e}")
        return {}

    nifty_units = 0.0
    total_invested = 0.0

    for _, row in snaps.iterrows():
        month = row['month']
        amount = row['invested']
        # find nifty price on or before this month
        available = hist[hist.index <= month]
        if available.empty:
            continue
        nifty_price = float(available.iloc[-1])
        nifty_units += amount / nifty_price
        total_invested += amount

    nifty_end_price = float(hist.iloc[-1])
    nifty_current_value = nifty_units * nifty_end_price
    nifty_pnl = nifty_current_value - total_invested
    nifty_returns = (nifty_pnl / total_invested * 100) if total_invested > 0 else 0

    summary = get_bt_summary(run_id)
    bt_realised = summary.get('total_realised_pnl', 0)

    # Add unrealised P&L of open positions at end date for a fair comparison
    conn = get_bt_connection()
    last_month = pd.read_sql_query(
        "SELECT MAX(month) as m FROM bt_portfolio_state WHERE run_id = ?", conn, params=(run_id,)
    ).iloc[0]['m']
    open_positions = pd.read_sql_query(
        "SELECT symbol, quantity, avg_price FROM bt_portfolio_state WHERE run_id = ? AND month = ?",
        conn, params=(run_id, last_month)
    ) if last_month else pd.DataFrame()
    conn.close()

    unrealised_pnl = 0.0
    fetch_start = (datetime.strptime(end_date, '%Y-%m-%d') - relativedelta(days=10)).strftime('%Y-%m-%d')
    for _, pos in open_positions.iterrows():
        sym_hist = _fetch_history(pos['symbol'], fetch_start, end_dt_plus1)
        end_price = _price_on_or_before(sym_hist, end_date) if not sym_hist.empty else None
        if end_price:
            unrealised_pnl += (end_price - pos['avg_price']) * pos['quantity']

    bt_total_pnl = bt_realised + unrealised_pnl
    bt_returns = (bt_total_pnl / total_invested * 100) if total_invested > 0 else 0

    return {
        'total_invested': round(total_invested, 2),
        'nifty': {
            'pnl': round(nifty_pnl, 2),
            'returns_%': round(nifty_returns, 2),
            'current_value': round(nifty_current_value, 2),
        },
        'backtest': {
            'pnl': round(bt_total_pnl, 2),
            'returns_%': round(bt_returns, 2),
            'realised_pnl': round(bt_realised, 2),
            'unrealised_pnl': round(unrealised_pnl, 2),
        },
        'outperformance_%': round(bt_returns - nifty_returns, 2),
    }


def delete_bt_run(run_id: int):
    conn = get_bt_connection()
    c = conn.cursor()
    c.execute("DELETE FROM bt_runs WHERE id = ?", (run_id,))
    c.execute("DELETE FROM bt_monthly_snapshots WHERE run_id = ?", (run_id,))
    c.execute("DELETE FROM bt_portfolio_state WHERE run_id = ?", (run_id,))
    conn.commit()
    conn.close()
