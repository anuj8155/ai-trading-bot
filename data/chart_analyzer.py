"""
data/chart_analyzer.py
Detect candlestick patterns and compute support/resistance levels.
Optionally generate mplfinance chart images for Gemini visual analysis.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List, Optional, Any

import numpy as np
import pandas as pd
from loguru import logger

import config


# ── Candlestick pattern detection ─────────────────────────────────────────────

def _body(df: pd.DataFrame, i: int) -> float:
    return abs(df["Close"].iloc[i] - df["Open"].iloc[i])


def _candle_range(df: pd.DataFrame, i: int) -> float:
    return df["High"].iloc[i] - df["Low"].iloc[i]


def _is_bullish(df: pd.DataFrame, i: int) -> bool:
    return df["Close"].iloc[i] > df["Open"].iloc[i]


def _is_bearish(df: pd.DataFrame, i: int) -> bool:
    return df["Close"].iloc[i] < df["Open"].iloc[i]


def detect_doji(df: pd.DataFrame, i: int, threshold: float = 0.05) -> bool:
    """Doji: body is very small relative to candle range."""
    rng = _candle_range(df, i)
    if rng == 0:
        return False
    return _body(df, i) / rng < threshold


def detect_hammer(df: pd.DataFrame, i: int) -> bool:
    """Hammer / Pin bar: long lower wick, small body near top."""
    body = _body(df, i)
    rng = _candle_range(df, i)
    if rng == 0 or body == 0:
        return False
    upper_wick = df["High"].iloc[i] - max(df["Open"].iloc[i], df["Close"].iloc[i])
    lower_wick = min(df["Open"].iloc[i], df["Close"].iloc[i]) - df["Low"].iloc[i]
    return lower_wick >= 2 * body and upper_wick <= body * 0.3


def detect_inverted_hammer(df: pd.DataFrame, i: int) -> bool:
    """Inverted Hammer: long upper wick, small body near bottom."""
    body = _body(df, i)
    rng = _candle_range(df, i)
    if rng == 0 or body == 0:
        return False
    upper_wick = df["High"].iloc[i] - max(df["Open"].iloc[i], df["Close"].iloc[i])
    lower_wick = min(df["Open"].iloc[i], df["Close"].iloc[i]) - df["Low"].iloc[i]
    return upper_wick >= 2 * body and lower_wick <= body * 0.3


def detect_shooting_star(df: pd.DataFrame, i: int) -> bool:
    """Shooting Star: bearish version of inverted hammer."""
    return _is_bearish(df, i) and detect_inverted_hammer(df, i)


def detect_bullish_engulfing(df: pd.DataFrame, i: int) -> bool:
    if i < 1:
        return False
    return (
        _is_bearish(df, i - 1)
        and _is_bullish(df, i)
        and df["Open"].iloc[i] <= df["Close"].iloc[i - 1]
        and df["Close"].iloc[i] >= df["Open"].iloc[i - 1]
    )


def detect_bearish_engulfing(df: pd.DataFrame, i: int) -> bool:
    if i < 1:
        return False
    return (
        _is_bullish(df, i - 1)
        and _is_bearish(df, i)
        and df["Open"].iloc[i] >= df["Close"].iloc[i - 1]
        and df["Close"].iloc[i] <= df["Open"].iloc[i - 1]
    )


def detect_morning_star(df: pd.DataFrame, i: int) -> bool:
    if i < 2:
        return False
    c1_bearish = _is_bearish(df, i - 2)
    c2_small = _body(df, i - 1) < _body(df, i - 2) * 0.3
    c3_bullish = _is_bullish(df, i)
    c3_closes_above_mid = df["Close"].iloc[i] > (df["Open"].iloc[i - 2] + df["Close"].iloc[i - 2]) / 2
    return c1_bearish and c2_small and c3_bullish and c3_closes_above_mid


def detect_evening_star(df: pd.DataFrame, i: int) -> bool:
    if i < 2:
        return False
    c1_bullish = _is_bullish(df, i - 2)
    c2_small = _body(df, i - 1) < _body(df, i - 2) * 0.3
    c3_bearish = _is_bearish(df, i)
    c3_closes_below_mid = df["Close"].iloc[i] < (df["Open"].iloc[i - 2] + df["Close"].iloc[i - 2]) / 2
    return c1_bullish and c2_small and c3_bearish and c3_closes_below_mid


def detect_three_white_soldiers(df: pd.DataFrame, i: int) -> bool:
    if i < 2:
        return False
    return (
        _is_bullish(df, i - 2)
        and _is_bullish(df, i - 1)
        and _is_bullish(df, i)
        and df["Close"].iloc[i] > df["Close"].iloc[i - 1] > df["Close"].iloc[i - 2]
        and df["Open"].iloc[i - 1] > df["Open"].iloc[i - 2]
        and df["Open"].iloc[i] > df["Open"].iloc[i - 1]
    )


def detect_three_black_crows(df: pd.DataFrame, i: int) -> bool:
    if i < 2:
        return False
    return (
        _is_bearish(df, i - 2)
        and _is_bearish(df, i - 1)
        and _is_bearish(df, i)
        and df["Close"].iloc[i] < df["Close"].iloc[i - 1] < df["Close"].iloc[i - 2]
        and df["Open"].iloc[i - 1] < df["Open"].iloc[i - 2]
        and df["Open"].iloc[i] < df["Open"].iloc[i - 1]
    )


def detect_piercing_line(df: pd.DataFrame, i: int) -> bool:
    if i < 1:
        return False
    prev_mid = (df["Open"].iloc[i - 1] + df["Close"].iloc[i - 1]) / 2
    return (
        _is_bearish(df, i - 1)
        and _is_bullish(df, i)
        and df["Open"].iloc[i] < df["Close"].iloc[i - 1]
        and df["Close"].iloc[i] > prev_mid
        and df["Close"].iloc[i] < df["Open"].iloc[i - 1]
    )


def detect_dark_cloud_cover(df: pd.DataFrame, i: int) -> bool:
    if i < 1:
        return False
    prev_mid = (df["Open"].iloc[i - 1] + df["Close"].iloc[i - 1]) / 2
    return (
        _is_bullish(df, i - 1)
        and _is_bearish(df, i)
        and df["Open"].iloc[i] > df["Close"].iloc[i - 1]
        and df["Close"].iloc[i] < prev_mid
        and df["Close"].iloc[i] > df["Open"].iloc[i - 1]
    )


def detect_spinning_top(df: pd.DataFrame, i: int) -> bool:
    """Spinning top: small body with roughly equal wicks."""
    body = _body(df, i)
    rng = _candle_range(df, i)
    if rng == 0:
        return False
    upper_wick = df["High"].iloc[i] - max(df["Open"].iloc[i], df["Close"].iloc[i])
    lower_wick = min(df["Open"].iloc[i], df["Close"].iloc[i]) - df["Low"].iloc[i]
    return body / rng < 0.3 and abs(upper_wick - lower_wick) < rng * 0.2


# ── Pattern summary ────────────────────────────────────────────────────────────

def get_patterns(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Detect all patterns on the last 3 candles.
    Returns a dict: pattern_name → bool, plus 'bullish_patterns' and 'bearish_patterns' lists.
    """
    if len(df) < 3:
        return {}

    i = len(df) - 1

    patterns: Dict[str, bool] = {
        # Neutral
        "doji": detect_doji(df, i),
        "spinning_top": detect_spinning_top(df, i),
        # Bullish
        "hammer": detect_hammer(df, i),
        "inverted_hammer": detect_inverted_hammer(df, i),
        "bullish_engulfing": detect_bullish_engulfing(df, i),
        "morning_star": detect_morning_star(df, i),
        "three_white_soldiers": detect_three_white_soldiers(df, i),
        "piercing_line": detect_piercing_line(df, i),
        # Bearish
        "shooting_star": detect_shooting_star(df, i),
        "bearish_engulfing": detect_bearish_engulfing(df, i),
        "evening_star": detect_evening_star(df, i),
        "three_black_crows": detect_three_black_crows(df, i),
        "dark_cloud_cover": detect_dark_cloud_cover(df, i),
    }

    bullish_signals = [k for k, v in patterns.items() if v and k in {
        "hammer", "inverted_hammer", "bullish_engulfing", "morning_star",
        "three_white_soldiers", "piercing_line"
    }]
    bearish_signals = [k for k, v in patterns.items() if v and k in {
        "shooting_star", "bearish_engulfing", "evening_star",
        "three_black_crows", "dark_cloud_cover"
    }]

    return {
        **patterns,
        "bullish_patterns": bullish_signals,
        "bearish_patterns": bearish_signals,
        "has_bullish_pattern": len(bullish_signals) > 0,
        "has_bearish_pattern": len(bearish_signals) > 0,
    }


# ── Support & Resistance ───────────────────────────────────────────────────────

def get_support_resistance(df: pd.DataFrame, n_levels: int = 3) -> Dict[str, List[float]]:
    """
    Identify key support and resistance levels using pivot points and swing highs/lows.
    """
    if len(df) < 10:
        return {"support": [], "resistance": []}

    # Classic Pivot Point (based on last complete candle)
    h = float(df["High"].iloc[-2])
    l = float(df["Low"].iloc[-2])
    c = float(df["Close"].iloc[-2])
    pivot = (h + l + c) / 3

    r1 = 2 * pivot - l
    r2 = pivot + (h - l)
    r3 = h + 2 * (pivot - l)
    s1 = 2 * pivot - h
    s2 = pivot - (h - l)
    s3 = l - 2 * (h - pivot)

    # Swing highs/lows over lookback window
    window = min(len(df), 50)
    recent = df.tail(window)
    highs = recent["High"].nlargest(n_levels).tolist()
    lows = recent["Low"].nsmallest(n_levels).tolist()

    resistance = sorted(set([round(r1, 2), round(r2, 2), round(r3, 2)] + [round(v, 2) for v in highs]))[:n_levels + 2]
    support = sorted(set([round(s1, 2), round(s2, 2), round(s3, 2)] + [round(v, 2) for v in lows]), reverse=True)[:n_levels + 2]

    return {
        "pivot": round(pivot, 2),
        "resistance": resistance,
        "support": support,
    }


# ── Chart image generation ────────────────────────────────────────────────────

def generate_chart_image(
    df: pd.DataFrame,
    symbol: str,
    save_path: Optional[str] = None,
    n_candles: int = 60,
) -> Optional[str]:
    """
    Generate a candlestick chart with volume using mplfinance.
    Returns the path to the saved PNG image, or None on failure.
    """
    try:
        import mplfinance as mpf

        plot_df = df.tail(n_candles).copy()
        plot_df.index = pd.to_datetime(plot_df.index)

        if save_path is None:
            save_path = str(config.CHART_CACHE_DIR / f"{symbol}_chart.png")

        mpf.plot(
            plot_df,
            type="candle",
            volume=True,
            style="charles",
            title=f"{symbol} — {n_candles} candles",
            savefig=save_path,
            figsize=(12, 6),
        )
        logger.debug(f"Chart saved: {save_path}")
        return save_path
    except Exception as exc:
        logger.error(f"generate_chart_image({symbol}): {exc}")
        return None
