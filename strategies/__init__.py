import importlib
import pkgutil
import os
import sqlite3
from pathlib import Path

_STRATEGIES_DIR = Path(__file__).parent
_DB_PATH = _STRATEGIES_DIR.parent / "data" / "quintesa.db"
DEFAULT_STRATEGY = "adaptive_momentum"


def _ensure_settings_table():
    conn = sqlite3.connect(_DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    conn.execute(
        "INSERT OR IGNORE INTO settings (key, value) VALUES ('active_strategy', ?)",
        (DEFAULT_STRATEGY,)
    )
    conn.commit()
    conn.close()


def list_strategies() -> list[dict]:
    strategies = []
    for finder, name, _ in pkgutil.iter_modules([str(_STRATEGIES_DIR)]):
        try:
            mod = importlib.import_module(f"strategies.{name}")
            if hasattr(mod, "METADATA") and hasattr(mod, "pick_top_candidates"):
                strategies.append({**mod.METADATA, "module": name})
        except Exception:
            pass
    return strategies


def get_active_strategy_id() -> str:
    _ensure_settings_table()
    conn = sqlite3.connect(_DB_PATH)
    row = conn.execute("SELECT value FROM settings WHERE key='active_strategy'").fetchone()
    conn.close()
    return row[0] if row else DEFAULT_STRATEGY


def set_active_strategy(strategy_id: str):
    _ensure_settings_table()
    conn = sqlite3.connect(_DB_PATH)
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('active_strategy', ?)", (strategy_id,))
    conn.commit()
    conn.close()


def get_active_strategy():
    strategy_id = get_active_strategy_id()
    mod = importlib.import_module(f"strategies.{strategy_id}")
    return mod
