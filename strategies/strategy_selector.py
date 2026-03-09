"""
strategies/strategy_selector.py
Auto-select and parameterise the best strategy based on current market conditions.
Market conditions detected via ADX (trend) and Bollinger Band width (volatility).
"""

from __future__ import annotations

from typing import Dict, Optional

from loguru import logger

import config
from data import market_data, technical_indicators


# ── Market condition detection ─────────────────────────────────────────────────

def detect_market_condition(nifty_symbol: str = "^NSEI") -> str:
    """
    Determine current market condition using NIFTY indicators.
    Returns: 'trending' | 'sideways' | 'volatile'
    """
    df = market_data.get_historical_data(nifty_symbol, interval="5m", n_candles=50)
    if df.empty:
        logger.warning("Could not fetch NIFTY data — defaulting to 'sideways'")
        return "sideways"

    indicators = technical_indicators.calculate_all(df)
    adx = indicators.get("adx", 20)
    bb_bandwidth = indicators.get("bb_bandwidth", 0.05)

    if adx > config.ADX_TREND_THRESHOLD and bb_bandwidth < 0.10:
        condition = "trending"
    elif bb_bandwidth > 0.12:
        condition = "volatile"
    else:
        condition = "sideways"

    logger.info(f"Market condition: {condition} (ADX={adx:.1f}, BB_width={bb_bandwidth:.4f})")
    return condition


# ── Strategy parameter presets ─────────────────────────────────────────────────

_PRESETS: Dict[str, Dict] = {
    "trending": {
        "description": "Trend-following — use EMA crossovers and Supertrend",
        "confidence_threshold": 65,
        "primary_signal": "ema_crossover",
        "use_supertrend": True,
        "rsi_filter": False,       # RSI less important in trending markets
        "target_multiplier": 3.0,  # wider targets
        "sl_multiplier": 1.5,
    },
    "sideways": {
        "description": "Mean-reversion — use RSI extremes and Bollinger Band bounces",
        "confidence_threshold": 72,
        "primary_signal": "bb_bounce",
        "use_supertrend": False,
        "rsi_filter": True,
        "target_multiplier": 2.0,
        "sl_multiplier": 1.0,
    },
    "volatile": {
        "description": "Reduced size / high-confidence only — breakout setups",
        "confidence_threshold": 80,  # require higher confidence in volatile markets
        "primary_signal": "breakout",
        "use_supertrend": True,
        "rsi_filter": True,
        "target_multiplier": 2.5,
        "sl_multiplier": 2.0,
    },
}


def get_strategy_params(condition: Optional[str] = None) -> Dict:
    """
    Return strategy parameters for the given (or detected) market condition.
    """
    if condition is None:
        condition = detect_market_condition()
    params = _PRESETS.get(condition, _PRESETS["sideways"]).copy()
    params["market_condition"] = condition
    return params


def adjust_confidence_threshold(params: Dict) -> int:
    """Return the adjusted confidence threshold for the current conditions."""
    return params.get("confidence_threshold", config.CONFIDENCE_THRESHOLD)
