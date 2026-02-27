"""Neon PostgreSQL Database"""
import psycopg2
from config import DATABASE_URL
from logger import get_logger

logger = get_logger(__name__)

def get_connection():
    return psycopg2.connect(DATABASE_URL)

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    
    tables = [
        """CREATE TABLE IF NOT EXISTS universe (
            symbol TEXT PRIMARY KEY,
            sector TEXT NOT NULL,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS prices (
            symbol TEXT,
            date TEXT,
            close REAL,
            PRIMARY KEY (symbol, date)
        )""",
        """CREATE TABLE IF NOT EXISTS holdings (
            symbol TEXT PRIMARY KEY,
            sector TEXT,
            status TEXT CHECK(status IN ('Active', 'Red', 'Amber')),
            entry_date TEXT,
            avg_price REAL,
            quantity INTEGER,
            invested_amount REAL
        )""",
        """CREATE TABLE IF NOT EXISTS transactions (
            id SERIAL PRIMARY KEY,
            symbol TEXT,
            action TEXT CHECK(action IN ('BUY', 'SELL')),
            date TEXT,
            price REAL,
            quantity INTEGER,
            amount REAL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS execution_log (
            id SERIAL PRIMARY KEY,
            run_date TEXT UNIQUE,
            status TEXT,
            message TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""
    ]
    
    for table_sql in tables:
        cursor.execute(table_sql)
    
    conn.commit()
    cursor.close()
    conn.close()
    logger.info("Neon database initialized")

if __name__ == "__main__":
    init_db()
