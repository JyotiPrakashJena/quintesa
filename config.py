"""
Quintesa Configuration
Centralized settings for the sector rotation system
"""
import os
from pathlib import Path

# Project paths
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

# Database - Neon PostgreSQL (use environment variable for production)
DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql://neondb_owner:npg_eEMbkT0xR3sW@ep-quiet-forest-a1zpw1j1-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require')

# Data settings
MIN_HISTORY_MONTHS = 13
LOOKBACK_MONTHS = 12
INVESTMENT_PER_STOCK = 5000
MAX_MONTHLY_CAPITAL = 100000

# Execution mode
PAPER_MODE = True  # Set to False for live trading

# Logging
LOG_LEVEL = "INFO"
LOG_FILE = LOGS_DIR / "quintesa.log"

# NSE data
NSE_INDICES_URL = "https://www.nseindia.com/api/equity-stockIndices?index=NIFTY%20500"
REQUEST_TIMEOUT = 10

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)
