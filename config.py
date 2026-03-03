import os
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
IS_CLOUD = os.getenv('STREAMLIT_SHARING') or os.getenv('STREAMLIT_RUNTIME_ENV')
LOGS_DIR = Path("/tmp/logs") if IS_CLOUD else BASE_DIR / "logs"
DB_PATH = DATA_DIR / "quintesa.db"

MIN_HISTORY_MONTHS = 13
LOOKBACK_MONTHS = 12
INVESTMENT_PER_STOCK = 5000
MAX_MONTHLY_CAPITAL = 100000
PAPER_MODE = True

LOG_LEVEL = "INFO"
LOG_FILE = LOGS_DIR / "quintesa.log"

NSE_INDICES_URL = "https://www.nseindia.com/api/equity-stockIndices?index=NIFTY%20500"
REQUEST_TIMEOUT = 10

DATA_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)
