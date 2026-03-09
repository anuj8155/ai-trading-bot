"""
ai/confidence_scorer.py
Calculate a 0–100 confidence score by combining multiple analysis factors.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional

import pytz
from loguru import logger

import config


def _time_of_day_factor() -> float:
    """
    Return a multiplier (0.7–1.0) based on IST time-of-day.
    Mid-session (11:00–13:30) = 1.0 (highest reliability).
    Open/close = 0.7 (more noise).
    """
    tz = pytz.timezone(config.TIMEZONE)
    now = datetime.now(tz)
    hour = now.hour + now.minute / 60.0

    if 9.25 <= hour < 9.5:    # Opening auction
        return 0.7
    elif 9.5 <= hour < 11.0:  # First 90 minutes
        return 0.85
    elif 11.0 <= hour < 13.5: # Mid-session — most reliable
        return 1.0
    elif 13.5 <= hour < 14.5: # Afternoon
        return 0.9
    elif 14.5 <= hour < 15.5: # Close — square-off time
        return 0.75
    return 0.8


def score(
    indicators: Dict,
    patterns: Dict,
    news_summary: Dict,
    deepseek_result: Optional[Dict],
    gemini_result: Optional[Dict],
    direction: str = "BUY",
) -> float:
    """
    Compute a weighted confidence score (0–100).

    Parameters
    ----------
    indicators   : output of technical_indicators.calculate_all()
    patterns     : output of chart_analyzer.get_patterns()
    news_summary : output of news_impact.get_news_summary_score()
    deepseek_result : output of deepseek_engine.analyze() (may be None)
    gemini_result   : output of gemini_engine.analyze_chart() (may be None)
    direction    : "BUY" or "SELL"

    Returns
    -------
    float : 0–100 confidence score
    """
    is_buy = direction.upper() == "BUY"

    # ── Technical Analysis score (40 %) ───────────────────────────────────────
    tech_points = 0.0
    max_tech = 0.0

    def award(condition: bool, points: float):
        nonlocal tech_points, max_tech
        max_tech += points
        if condition:
            tech_points += points

    award(not indicators.get("rsi_overbought") if is_buy else not indicators.get("rsi_oversold"), 10)
    award(indicators.get("macd_bullish_cross") if is_buy else indicators.get("macd_bearish_cross"), 15)
    award(indicators.get("price_above_vwap") if is_buy else not indicators.get("price_above_vwap"), 10)
    award(indicators.get("ema_golden_cross") if is_buy else indicators.get("ema_death_cross"), 15)
    award(indicators.get("ema9_above_ema21") if is_buy else not indicators.get("ema9_above_ema21"), 10)
    award(indicators.get("ema21_above_ema50") if is_buy else not indicators.get("ema21_above_ema50"), 10)
    award(indicators.get("supertrend_bullish") if is_buy else indicators.get("supertrend_bullish") is False, 15)
    award(indicators.get("is_trending"), 10)
    award(indicators.get("volume_spike"), 15)

    technical_score = (tech_points / max_tech * 100) if max_tech else 50.0

    # ── News sentiment score (30 %) ───────────────────────────────────────────
    raw_news_score = news_summary.get("news_score", 50.0)
    if is_buy:
        news_score = raw_news_score          # higher = better for buy
    else:
        news_score = 100 - raw_news_score    # lower news_score = better for sell

    # ── Pattern confirmation ──────────────────────────────────────────────────
    pattern_bonus = 0.0
    if is_buy and patterns.get("has_bullish_pattern"):
        pattern_bonus = 10.0
    elif not is_buy and patterns.get("has_bearish_pattern"):
        pattern_bonus = 10.0
    # Penalise conflicting patterns
    if is_buy and patterns.get("has_bearish_pattern"):
        pattern_bonus -= 5.0
    elif not is_buy and patterns.get("has_bullish_pattern"):
        pattern_bonus -= 5.0

    technical_score = min(100, technical_score + pattern_bonus)

    # ── DeepSeek AI score (20 %) ──────────────────────────────────────────────
    deepseek_score = 50.0
    if deepseek_result:
        ds_conf = float(deepseek_result.get("confidence", 50))
        ds_action = deepseek_result.get("action", "HOLD").upper()
        if ds_action == direction.upper():
            deepseek_score = ds_conf
        elif ds_action == "HOLD":
            deepseek_score = 50.0
        else:
            deepseek_score = 100 - ds_conf   # opposite direction → low confidence

    # ── Gemini visual analysis score (10 %) ───────────────────────────────────
    gemini_score = 50.0
    if gemini_result:
        gem_conf = float(gemini_result.get("confidence", 50))
        gem_trend = gemini_result.get("trend", "sideways").lower()
        if (is_buy and gem_trend == "bullish") or (not is_buy and gem_trend == "bearish"):
            gemini_score = gem_conf
        elif gem_trend == "sideways":
            gemini_score = 50.0
        else:
            gemini_score = 100 - gem_conf

    # ── Weighted combination ──────────────────────────────────────────────────
    raw = (
        technical_score * config.WEIGHT_TECHNICAL
        + news_score * config.WEIGHT_NEWS
        + deepseek_score * config.WEIGHT_DEEPSEEK
        + gemini_score * config.WEIGHT_GEMINI
    )

    # Apply time-of-day adjustment
    time_factor = _time_of_day_factor()
    final = raw * time_factor

    final = max(0.0, min(100.0, final))
    logger.debug(
        f"Confidence [{direction}]: tech={technical_score:.1f} news={news_score:.1f} "
        f"ds={deepseek_score:.1f} gem={gemini_score:.1f} → {final:.1f}"
    )
    return round(final, 1)
