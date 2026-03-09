"""
strategies/delivery_hint.py
Bonus feature: suggest stocks worth holding for delivery instead of intraday square-off.
NOT for auto-execution — only generates Telegram alerts and dashboard suggestions.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd
from loguru import logger

import config
from data import market_data, technical_indicators


def _weekly_trend_bullish(symbol: str) -> bool:
    """Check if weekly EMA9 > EMA21 > EMA50 (long-term uptrend)."""
    df = market_data.get_historical_data(symbol, interval="1d", n_candles=200)
    if df.empty or len(df) < 60:
        return False
    close = df["Close"]
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    return (
        float(ema9.iloc[-1]) > float(ema21.iloc[-1])
        and float(ema21.iloc[-1]) > float(ema50.iloc[-1])
    )


def _rsi_not_overbought(symbol: str) -> bool:
    """RSI on daily timeframe should not be overbought."""
    df = market_data.get_historical_data(symbol, interval="1d", n_candles=30)
    if df.empty:
        return True
    indicators = technical_indicators.calculate_all(df)
    rsi = indicators.get("rsi", 50)
    return rsi < config.RSI_OVERBOUGHT


def _news_has_positive_long_term(news_summary: Dict) -> bool:
    """High-impact positive news that is likely to have long-term effect."""
    return (
        news_summary.get("sentiment") == "Positive"
        and news_summary.get("max_impact", 0) >= 50
        and news_summary.get("article_count", 0) >= 2
    )


def generate_delivery_hint(
    symbol: str,
    signal: Dict,
    news_summary: Optional[Dict] = None,
) -> Optional[Dict]:
    """
    Evaluate whether a stock from an intraday signal is also suitable for delivery.

    Returns a delivery hint dict or None if conditions not met.
    """
    reasons: List[str] = []

    # Condition 1: Strong uptrend on daily / weekly chart
    if _weekly_trend_bullish(symbol):
        reasons.append("Strong weekly uptrend (EMA9 > EMA21 > EMA50)")

    # Condition 2: RSI not overbought on daily chart
    if _rsi_not_overbought(symbol):
        reasons.append("Daily RSI in healthy zone (not overbought)")

    # Condition 3: Positive long-term news impact
    if news_summary and _news_has_positive_long_term(news_summary):
        reasons.append(f"Positive high-impact news ({news_summary.get('article_count')} articles)")

    # Condition 4: High-confidence intraday signal backs the direction
    if signal.get("confidence", 0) >= 75 and signal.get("action") == "BUY":
        reasons.append(f"High-confidence BUY signal ({signal['confidence']:.0f}%)")

    # Need at least 2 conditions for a delivery hint
    if len(reasons) < 2:
        return None

    hint = {
        "symbol": symbol,
        "action": "HOLD_FOR_DELIVERY",
        "reasons": reasons,
        "confidence": signal.get("confidence", 0),
        "intraday_entry": signal.get("entry_price"),
        "message": (
            f"💡 DELIVERY HINT: Consider holding {symbol} — "
            + " + ".join(reasons[:2])
        ),
    }
    logger.info(f"Delivery hint generated for {symbol}: {reasons}")
    return hint


def scan_delivery_hints(
    watchlist: List[str],
    signals: List[Dict],
    news_by_symbol: Optional[Dict[str, Dict]] = None,
) -> List[Dict]:
    """
    Scan a list of active signals and return delivery hints where applicable.
    """
    hints: List[Dict] = []
    signals_by_symbol = {s["stock"]: s for s in signals}

    for symbol in watchlist:
        signal = signals_by_symbol.get(symbol)
        if signal is None:
            continue
        news_summary = (news_by_symbol or {}).get(symbol)
        hint = generate_delivery_hint(symbol, signal, news_summary)
        if hint:
            hints.append(hint)

    return hints
