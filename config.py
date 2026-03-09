"""
config.py - Central configuration for AI Trading Bot
All configurable parameters in one place.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── Watchlist ──────────────────────────────────────────────────────────────────
WATCHLIST = [
    "RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK",
    "SBIN", "BAJFINANCE", "HINDUNILVR", "ITC", "KOTAKBANK",
    "LT", "AXISBANK", "ASIANPAINT", "MARUTI", "TITAN",
    "SUNPHARMA", "WIPRO", "ULTRACEMCO", "NESTLEIND", "TECHM",
    "HCLTECH", "BHARTIARTL", "M&M", "POWERGRID", "NTPC",
    "ONGC", "DIVISLAB", "DRREDDY", "CIPLA", "TATAMOTORS",
]

# ── Capital & Risk ─────────────────────────────────────────────────────────────
CAPITAL = float(os.getenv("CAPITAL", 100000))           # ₹1,00,000
RISK_PER_TRADE = float(os.getenv("RISK_PER_TRADE", 0.02))   # 2% per trade
MAX_DAILY_LOSS = float(os.getenv("MAX_DAILY_LOSS", 0.05))    # 5% daily loss limit
MAX_OPEN_TRADES = int(os.getenv("MAX_OPEN_TRADES", 3))
MIN_RISK_REWARD = 2.0                                    # minimum 1:2 R:R
RISK_TOLERANCE = 0.10                                    # 10% tolerance for trade risk validation
DASHBOARD_PREVIEW_COUNT = 5                              # symbols shown in dashboard quick preview

# ── Signal Thresholds ──────────────────────────────────────────────────────────
CONFIDENCE_THRESHOLD = 70          # only trade when confidence >= 70 %
MIN_CONDITIONS_FOR_ENTRY = 3       # at least 3 of the entry conditions must be met

# ── Timing ────────────────────────────────────────────────────────────────────
TRADING_START = "09:30"            # IST – skip first 15 min
TRADING_END = "14:30"              # no new trades after 2:30 PM
SQUARE_OFF_TIME = "15:15"          # auto square-off all intraday positions
SCAN_INTERVAL = 300                # seconds between market scans (5 min)
TIMEZONE = "Asia/Kolkata"

# ── Technical Indicator Defaults ──────────────────────────────────────────────
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
EMA_SHORT = 9
EMA_MID = 21
EMA_LONG = 50
BB_PERIOD = 20
BB_STD = 2
ATR_PERIOD = 14
ADX_PERIOD = 14
ADX_TREND_THRESHOLD = 25          # ADX > 25 = trending market
SUPERTREND_PERIOD = 10
SUPERTREND_MULTIPLIER = 3
VOLUME_SPIKE_MULTIPLIER = 1.5     # volume > 1.5× avg = significant

# ── Candle Data ───────────────────────────────────────────────────────────────
CANDLES_TO_FETCH = 150            # store at least 150 candles per timeframe
TIMEFRAMES = ["1m", "5m", "15m", "1h", "1d"]

# ── Scoring Weights ───────────────────────────────────────────────────────────
WEIGHT_TECHNICAL = 0.40
WEIGHT_NEWS = 0.30
WEIGHT_DEEPSEEK = 0.20
WEIGHT_GEMINI = 0.10

# ── API Credentials (loaded from .env) ───────────────────────────────────────
ANGEL_ONE_API_KEY = os.getenv("ANGEL_ONE_API_KEY", "")
ANGEL_ONE_CLIENT_ID = os.getenv("ANGEL_ONE_CLIENT_ID", "")
ANGEL_ONE_PASSWORD = os.getenv("ANGEL_ONE_PASSWORD", "")
ANGEL_ONE_TOTP_SECRET = os.getenv("ANGEL_ONE_TOTP_SECRET", "")

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"
DEEPSEEK_MODEL_FAST = "deepseek-chat"
DEEPSEEK_MODEL_REASON = "deepseek-reasoner"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-2.0-flash"

NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# ── Paths ─────────────────────────────────────────────────────────────────────
import pathlib
BASE_DIR = pathlib.Path(__file__).parent
DATA_DIR = BASE_DIR / "data_store"
DATA_DIR.mkdir(exist_ok=True)
TRADE_HISTORY_FILE = DATA_DIR / "trade_history.json"
CHART_CACHE_DIR = DATA_DIR / "charts"
CHART_CACHE_DIR.mkdir(exist_ok=True)

# ── Logging ───────────────────────────────────────────────────────────────────
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / "trading_bot.log"
LOG_ROTATION = "1 day"
LOG_RETENTION = "7 days"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
