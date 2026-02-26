"""
Quintesa Database Module
Handles SQLite database initialization and schema
"""
import sqlite3
from config import DB_PATH
from logger import get_logger

logger = get_logger(__name__)

def init_db():
    """Initialize database with required tables"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Universe table - NIFTY500 stocks
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS universe (
            symbol TEXT PRIMARY KEY,
            sector TEXT NOT NULL,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Price data table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS prices (
            symbol TEXT,
            date TEXT,
            close REAL,
            PRIMARY KEY (symbol, date)
        )
    """)
    
    # Holdings table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS holdings (
            symbol TEXT PRIMARY KEY,
            sector TEXT,
            status TEXT CHECK(status IN ('Active', 'Red', 'Amber')),
            entry_date TEXT,
            avg_price REAL,
            quantity INTEGER,
            invested_amount REAL
        )
    """)
    
    # Transactions table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT,
            action TEXT CHECK(action IN ('BUY', 'SELL')),
            date TEXT,
            price REAL,
            quantity INTEGER,
            amount REAL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Execution log table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS execution_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_date TEXT UNIQUE,
            status TEXT,
            message TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    conn.commit()
    conn.close()
    logger.info("Database initialized successfully")

def get_connection():
    """Get database connection"""
    return sqlite3.connect(DB_PATH)

if __name__ == "__main__":
    init_db()
