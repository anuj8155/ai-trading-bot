"""
ai/signal_generator.py
Combine all analysis sources into a final BUY/SELL/HOLD signal.

Weighting:
  Technical Analysis : 40 %
  News Sentiment     : 30 %
  DeepSeek AI        : 20 %
  Gemini Visual      : 10 %
"""

from __future__ import annotations

from typing import Dict, Optional

from loguru import logger

import config
from ai import confidence_scorer
from ai import deepseek_engine
from ai import gemini_engine
from data import chart_analyzer
from data import technical_indicators
from news import news_impact
from news import news_scraper
from news import sentiment_analyzer


def generate_signal(
    symbol: str,
    df_5m,
    df_15m=None,
    broker=None,
    current_price: Optional[float] = None,
) -> Optional[Dict]:
    """
    Full analysis pipeline for a single stock symbol.

    Returns a signal dict or None if confidence < threshold or data missing.

    Signal dict keys:
        action, stock, entry_price, stop_loss, target_price,
        confidence, reasoning, delivery_hint, delivery_reason
    """
    if df_5m is None or df_5m.empty:
        logger.warning(f"No 5m candle data for {symbol}")
        return None

    # ── 1. Technical indicators ───────────────────────────────────────────────
    indicators = technical_indicators.calculate_all(df_5m)
    if not indicators:
        logger.warning(f"Could not compute indicators for {symbol}")
        return None

    current_price = current_price or indicators.get("close", 0.0)
    if not current_price:
        return None

    # ── 2. Chart patterns ─────────────────────────────────────────────────────
    patterns = chart_analyzer.get_patterns(df_5m)
    sr = chart_analyzer.get_support_resistance(df_5m)

    # ── 3. News analysis ──────────────────────────────────────────────────────
    raw_news = news_scraper.get_stock_news(symbol)
    enriched_news = sentiment_analyzer.analyze_batch(raw_news, delay=0.3)
    news_summary = news_impact.get_news_summary_score(enriched_news, symbol)

    # ── 4. Chart image for Gemini ─────────────────────────────────────────────
    chart_path = chart_analyzer.generate_chart_image(df_5m, symbol)
    gemini_result = None
    if chart_path:
        gemini_result = gemini_engine.analyze_chart(chart_path, symbol)

    # ── 5. Determine preliminary direction (for DeepSeek + scorer) ───────────
    prelim_direction = _preliminary_direction(indicators, patterns, news_summary)

    # ── 6. DeepSeek deep analysis ─────────────────────────────────────────────
    deepseek_result = deepseek_engine.analyze(
        symbol, indicators, patterns, news_summary, current_price
    )

    # Prefer DeepSeek's action if it has high confidence
    if deepseek_result and deepseek_result.get("confidence", 0) >= 60:
        direction = deepseek_result.get("action", prelim_direction).upper()
        if direction not in {"BUY", "SELL", "HOLD"}:
            direction = prelim_direction
    else:
        direction = prelim_direction

    if direction == "HOLD":
        logger.info(f"{symbol}: direction=HOLD — skipping signal")
        return None

    # ── 7. Confidence score ───────────────────────────────────────────────────
    confidence = confidence_scorer.score(
        indicators, patterns, news_summary, deepseek_result, gemini_result, direction
    )

    if confidence < config.CONFIDENCE_THRESHOLD:
        logger.info(f"{symbol}: confidence={confidence} < threshold={config.CONFIDENCE_THRESHOLD}")
        return None

    # ── 8. Entry, SL, Target ──────────────────────────────────────────────────
    atr = indicators.get("atr", current_price * 0.005)

    if deepseek_result and deepseek_result.get("entry_price"):
        entry = float(deepseek_result["entry_price"])
        sl = float(deepseek_result.get("stop_loss", 0) or 0)
        target = float(deepseek_result.get("target_price", 0) or 0)
    else:
        entry = current_price
        sl = 0.0
        target = 0.0

    # Fallback: ATR-based SL and 1:2 target
    if direction == "BUY":
        sl = sl or round(entry - 1.5 * atr, 2)
        target = target or round(entry + 3.0 * atr, 2)
    else:
        sl = sl or round(entry + 1.5 * atr, 2)
        target = target or round(entry - 3.0 * atr, 2)

    # Ensure minimum 1:2 R:R
    risk = abs(entry - sl)
    reward = abs(target - entry)
    if risk > 0 and reward / risk < config.MIN_RISK_REWARD:
        if direction == "BUY":
            target = round(entry + risk * config.MIN_RISK_REWARD, 2)
        else:
            target = round(entry - risk * config.MIN_RISK_REWARD, 2)

    # ── 9. Delivery hint ──────────────────────────────────────────────────────
    delivery_hint = False
    delivery_reason = None
    if deepseek_result:
        delivery_hint = bool(deepseek_result.get("delivery_hint", False))
        delivery_reason = deepseek_result.get("delivery_reason")

    reasoning = (
        deepseek_result.get("reasoning", "")
        if deepseek_result
        else f"Technical setup: {direction} signal with {confidence:.0f}% confidence."
    )

    signal = {
        "action": direction,
        "stock": symbol,
        "entry_price": round(entry, 2),
        "stop_loss": round(sl, 2),
        "target_price": round(target, 2),
        "confidence": confidence,
        "reasoning": reasoning,
        "delivery_hint": delivery_hint,
        "delivery_reason": delivery_reason,
        "indicators": indicators,
        "patterns": {
            "bullish": patterns.get("bullish_patterns", []),
            "bearish": patterns.get("bearish_patterns", []),
        },
        "news_summary": news_summary,
        "support_resistance": sr,
    }

    logger.info(
        f"SIGNAL [{symbol}]: {direction} @ ₹{entry} | SL=₹{sl} | T=₹{target} | Conf={confidence}%"
    )
    return signal


# ── Helpers ────────────────────────────────────────────────────────────────────

def _preliminary_direction(indicators: Dict, patterns: Dict, news_summary: Dict) -> str:
    """Simple vote-based preliminary direction before AI weighting."""
    buy_votes = 0
    sell_votes = 0

    if indicators.get("macd_bullish_cross"):
        buy_votes += 1
    if indicators.get("macd_bearish_cross"):
        sell_votes += 1
    if indicators.get("price_above_vwap"):
        buy_votes += 1
    else:
        sell_votes += 1
    if indicators.get("ema_golden_cross"):
        buy_votes += 1
    if indicators.get("ema_death_cross"):
        sell_votes += 1
    if indicators.get("ema9_above_ema21") and indicators.get("ema21_above_ema50"):
        buy_votes += 1
    elif not indicators.get("ema9_above_ema21") and not indicators.get("ema21_above_ema50"):
        sell_votes += 1
    if patterns.get("has_bullish_pattern"):
        buy_votes += 1
    if patterns.get("has_bearish_pattern"):
        sell_votes += 1
    if news_summary.get("sentiment") == "Positive":
        buy_votes += 1
    elif news_summary.get("sentiment") == "Negative":
        sell_votes += 1
    if indicators.get("supertrend_bullish"):
        buy_votes += 1
    elif indicators.get("supertrend_bullish") is False:
        sell_votes += 1

    if buy_votes >= config.MIN_CONDITIONS_FOR_ENTRY and buy_votes > sell_votes:
        return "BUY"
    elif sell_votes >= config.MIN_CONDITIONS_FOR_ENTRY and sell_votes > buy_votes:
        return "SELL"
    return "HOLD"
