# 🤖 AI Intraday Trading Bot / एआई इंट्राडे ट्रेडिंग बॉट

> **Fully automated AI-powered intraday trading bot for the Indian stock market (NSE/BSE)**  
> DeepSeek AI + Google Gemini + Angel One SmartAPI

---

## ⚠️ RISK DISCLAIMER / जोखिम चेतावनी

> **IMPORTANT / महत्वपूर्ण**: Stock market trading involves significant financial risk. This bot is for **educational and research purposes only**. Past performance does not guarantee future results. **Never invest money you cannot afford to lose.** Always consult a SEBI-registered financial advisor before trading.
>
> **शेयर बाज़ार में ट्रेडिंग में बड़ा वित्तीय जोखिम होता है। यह बॉट केवल शैक्षिक उद्देश्यों के लिए है। अपनी जमा-पूंजी को दांव पर न लगाएं।**

---

## 📋 Table of Contents / विषय-सूची

- [Features / विशेषताएं](#features)
- [Architecture / संरचना](#architecture)
- [Prerequisites / पूर्वापेक्षाएं](#prerequisites)
- [API Key Setup / API कुंजी सेटअप](#api-key-setup)
- [Installation / इंस्टालेशन](#installation)
- [Configuration / कॉन्फ़िगरेशन](#configuration)
- [Running the Bot / बॉट चलाएं](#running-the-bot)
- [Backtesting / बैकटेस्टिंग](#backtesting)
- [Dashboard / डैशबोर्ड](#dashboard)
- [Troubleshooting / समस्या निवारण](#troubleshooting)

---

## ✨ Features / विशेषताएं

| Feature | Description |
|---------|-------------|
| 🤖 **AI Analysis** | DeepSeek R1 reasoning + Google Gemini visual chart analysis |
| 📊 **Technical Indicators** | RSI, MACD, EMA (9/21/50), VWAP, Bollinger Bands, ATR, ADX, Supertrend |
| 🕯️ **Chart Patterns** | Auto-detect Hammer, Engulfing, Morning Star, Doji, and 10+ more patterns |
| 📰 **News Sentiment** | Real-time news via NewsAPI + Google RSS, sentiment scored by AI |
| 🏦 **Angel One Integration** | Full SmartAPI integration: login, orders, positions, P&L |
| ⚠️ **Risk Management** | 2% risk/trade, daily loss limit, trailing SL, auto square-off at 15:15 |
| 💡 **Delivery Hints** | Bonus: suggests stocks worth holding for delivery (not just intraday) |
| 📱 **Telegram Alerts** | Real-time trade alerts, daily reports, bot control via /commands |
| 📈 **Backtesting** | Historical simulation with equity curve and Sharpe ratio |
| 🖥️ **Streamlit Dashboard** | Live web dashboard with auto-refresh every 30 seconds |

---

## 🏗️ Architecture / संरचना

```
ai-trading-bot/
├── config.py                    # All configuration settings
├── main.py                      # Entry point
│
├── data/
│   ├── market_data.py           # yfinance + Angel One live data
│   ├── technical_indicators.py  # RSI, MACD, EMA, VWAP, BB, ATR, ADX, Supertrend
│   └── chart_analyzer.py        # Candlestick patterns + S&R + chart images
│
├── news/
│   ├── news_scraper.py          # NewsAPI + Google News RSS
│   ├── sentiment_analyzer.py    # AI sentiment scoring
│   └── news_impact.py           # Stock-specific impact scoring
│
├── ai/
│   ├── deepseek_engine.py       # DeepSeek R1 analysis
│   ├── gemini_engine.py         # Gemini visual analysis
│   ├── signal_generator.py      # BUY/SELL/HOLD signals
│   └── confidence_scorer.py     # 0–100% confidence score
│
├── trading/
│   ├── angel_one_broker.py      # SmartAPI wrapper
│   ├── order_manager.py         # Order lifecycle + trailing SL
│   ├── risk_manager.py          # Risk rules enforcement
│   └── portfolio_tracker.py     # P&L tracking + history
│
├── strategies/
│   ├── intraday_strategy.py     # Main trading loop
│   ├── delivery_hint.py         # Delivery hold suggestions
│   └── strategy_selector.py     # Market condition detection
│
├── alerts/
│   ├── telegram_bot.py          # Telegram bot
│   └── alert_manager.py         # Alert queue + rate limiting
│
├── backtest/
│   ├── backtester.py            # Walk-forward simulation
│   └── performance_report.py    # Metrics + equity curve
│
└── dashboard/
    └── app.py                   # Streamlit web UI
```

---

## 🔧 Prerequisites / पूर्वापेक्षाएं

- Python 3.10 or higher / Python 3.10 या उच्चतर
- Angel One trading account with SmartAPI access
- DeepSeek API key (https://platform.deepseek.com)
- Google Gemini API key (https://makersuite.google.com/app/apikey)
- NewsAPI key (https://newsapi.org) — free tier: 100 req/day
- Telegram Bot Token (via @BotFather)

---

## 🔑 API Key Setup / API कुंजी सेटअप

### 1. Angel One SmartAPI / एंजेल वन स्मार्टAPI

1. Log in to Angel One → **Profile** → **API Access** → Create API
2. Enable TOTP (Google Authenticator) on your account
3. Note your: **API Key**, **Client ID**, **Trading Password**, **TOTP Secret**

```
ANGEL_ONE_API_KEY=your_api_key
ANGEL_ONE_CLIENT_ID=your_client_id        # e.g., A123456
ANGEL_ONE_PASSWORD=your_trading_password
ANGEL_ONE_TOTP_SECRET=your_totp_secret    # base32 string from QR code
```

### 2. DeepSeek AI

1. Visit https://platform.deepseek.com → Sign up → API Keys → Create
2. Note your API key

```
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxx
```

### 3. Google Gemini (FREE tier)

1. Visit https://makersuite.google.com/app/apikey
2. Create API Key (free tier includes generous quotas)

```
GEMINI_API_KEY=AIzaSyxxxxxxxxxxxxxxxxxx
```

### 4. NewsAPI

1. Visit https://newsapi.org → Sign up (free: 100 req/day)

```
NEWS_API_KEY=your_newsapi_key
```

### 5. Telegram Bot

1. Open Telegram → Search **@BotFather** → `/newbot`
2. Get your Bot Token
3. Get your Chat ID: message @userinfobot

```
TELEGRAM_BOT_TOKEN=1234567890:AAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TELEGRAM_CHAT_ID=123456789
```

---

## 🚀 Installation / इंस्टालेशन

```bash
# 1. Clone the repository
git clone https://github.com/anuj8155/ai-trading-bot.git
cd ai-trading-bot

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate          # Linux/Mac
# venv\Scripts\activate           # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your API keys (nano .env or use any text editor)
```

---

## ⚙️ Configuration / कॉन्फ़िगरेशन

Edit `config.py` to customise:

```python
WATCHLIST = ["RELIANCE", "TCS", "INFY", ...]   # stocks to monitor
CAPITAL = 100000                                 # ₹1,00,000 starting capital
RISK_PER_TRADE = 0.02                           # 2% max risk per trade
MAX_DAILY_LOSS = 0.05                           # stop trading after 5% daily loss
MAX_OPEN_TRADES = 3                             # max simultaneous positions
CONFIDENCE_THRESHOLD = 70                       # minimum AI confidence to trade
TRADING_START = "09:30"                         # IST
TRADING_END = "14:30"                           # IST (no new trades after this)
SQUARE_OFF_TIME = "15:15"                       # auto close all intraday positions
```

---

## 🤖 Running the Bot / बॉट चलाएं

```bash
# Live trading mode
python main.py --mode live

# Backtest a specific stock (last 90 days)
python main.py --mode backtest --symbol RELIANCE --days 90

# Launch Streamlit dashboard
python main.py --mode dashboard
# or directly:
streamlit run dashboard/app.py
```

### स्वचालित startup (systemd / Linux)

```ini
# /etc/systemd/system/trading-bot.service
[Unit]
Description=AI Trading Bot
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/ai-trading-bot
ExecStart=/home/ubuntu/ai-trading-bot/venv/bin/python main.py --mode live
Restart=on-failure
RestartSec=30

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable trading-bot
sudo systemctl start trading-bot
sudo journalctl -u trading-bot -f
```

---

## 📊 Backtesting / बैकटेस्टिंग

```bash
# Backtest RELIANCE for last 90 days
python main.py --mode backtest --symbol RELIANCE --days 90

# Output example:
# ============================================================
#   BACKTEST PERFORMANCE REPORT — RELIANCE
#   Period: 90d
# ============================================================
#   Total Trades   : 47
#   Win Rate       : 57.45%
#   Total P&L      : ₹8,230.00
#   Sharpe Ratio   : 1.243
# ============================================================
```

Equity curve is saved to `data_store/equity_curve.png`.

---

## 🖥️ Dashboard / डैशबोर्ड

```bash
streamlit run dashboard/app.py
```

Open http://localhost:8501 in your browser.

Features:
- Real-time P&L, win rate, open positions
- Latest AI signals with confidence scores
- Active positions with live P&L
- Delivery hold hints section
- Trade history table with CSV export
- Equity curve chart
- Auto-refreshes every 30 seconds

---

## 🛡️ Risk Management Rules / जोखिम प्रबंधन नियम

The bot automatically enforces:

| Rule | Value |
|------|-------|
| Max risk per trade | 2% of capital |
| Daily loss limit | 5% of capital (trading stops) |
| Max simultaneous trades | 3 |
| Minimum Risk:Reward | 1:2 |
| No trades before | 9:30 AM IST |
| No new trades after | 2:30 PM IST |
| Auto square-off | 3:15 PM IST |
| Every trade must have SL | ✅ Enforced |

---

## 🔧 Troubleshooting / समस्या निवारण

**Q: Angel One login fails**
- Check TOTP secret is correct (base32 encoded)
- Ensure API is enabled in Angel One portal
- Check client ID format (usually like A123456)

**Q: No signals generated**
- Check that market is open (9:30 AM – 2:30 PM IST)
- Lower CONFIDENCE_THRESHOLD in config.py (e.g., to 60)
- Check API keys are valid in .env

**Q: DeepSeek API errors**
- Check DEEPSEEK_API_KEY is set correctly
- The bot will still work with technical-only signals

**Q: Gemini chart analysis fails**
- Ensure mplfinance is installed: `pip install mplfinance`
- Check GEMINI_API_KEY is set

**Q: yfinance returns no data**
- Some NSE symbols need `.NS` suffix (auto-handled)
- Check internet connectivity
- yfinance may have rate limits; bot handles retries

**Logs location / लॉग्स:** `logs/trading_bot.log`

---

## 📄 License

This project is for educational purposes. Use at your own risk.

---

*Built with ❤️ for Indian stock market traders*