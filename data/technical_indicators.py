"""
data/technical_indicators.py
Calculate RSI, MACD, EMA, VWAP, Bollinger Bands, ATR, ADX, Supertrend, Volume analysis.
Returns all indicators as a dict for easy downstream consumption.
"""

from __future__ import annotations

from typing import Dict, Any

import numpy as np
import pandas as pd

try:
    import ta
    TA_AVAILABLE = True
except ImportError:
    TA_AVAILABLE = False

from loguru import logger
import config


def calculate_rsi(close: pd.Series, period: int = config.RSI_PERIOD) -> pd.Series:
    """Wilder's RSI."""
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def calculate_macd(
    close: pd.Series,
    fast: int = config.MACD_FAST,
    slow: int = config.MACD_SLOW,
    signal: int = config.MACD_SIGNAL,
) -> Dict[str, pd.Series]:
    """MACD line, signal line, and histogram."""
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line
    return {"macd": macd_line, "signal": signal_line, "histogram": histogram}


def calculate_ema(close: pd.Series, period: int) -> pd.Series:
    """Exponential Moving Average."""
    return close.ewm(span=period, adjust=False).mean()


def calculate_vwap(df: pd.DataFrame) -> pd.Series:
    """
    Intraday VWAP.  Resets at the start of each trading day.
    Expects df with columns: High, Low, Close, Volume and a DatetimeIndex.
    """
    typical_price = (df["High"] + df["Low"] + df["Close"]) / 3
    tpv = typical_price * df["Volume"]

    dates = df.index.normalize()
    cumulative_tpv = tpv.groupby(dates).cumsum()
    cumulative_vol = df["Volume"].groupby(dates).cumsum()
    return cumulative_tpv / cumulative_vol.replace(0, np.nan)


def calculate_bollinger_bands(
    close: pd.Series,
    period: int = config.BB_PERIOD,
    num_std: float = config.BB_STD,
) -> Dict[str, pd.Series]:
    """Upper band, middle band (SMA), lower band."""
    middle = close.rolling(period).mean()
    std = close.rolling(period).std()
    return {
        "upper": middle + num_std * std,
        "middle": middle,
        "lower": middle - num_std * std,
        "bandwidth": (2 * num_std * std) / middle,
    }


def calculate_atr(df: pd.DataFrame, period: int = config.ATR_PERIOD) -> pd.Series:
    """Average True Range."""
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift()).abs()
    low_close = (df["Low"] - df["Close"].shift()).abs()
    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return true_range.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


def calculate_adx(df: pd.DataFrame, period: int = config.ADX_PERIOD) -> Dict[str, pd.Series]:
    """ADX, +DI, -DI using Wilder smoothing."""
    high = df["High"]
    low = df["Low"]
    close = df["Close"]

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

    atr = calculate_atr(df, period)

    plus_dm_s = pd.Series(plus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean()
    minus_dm_s = pd.Series(minus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean()

    plus_di = 100 * plus_dm_s / atr.replace(0, np.nan)
    minus_di = 100 * minus_dm_s / atr.replace(0, np.nan)

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1 / period, adjust=False).mean()

    return {"adx": adx, "plus_di": plus_di, "minus_di": minus_di}


def calculate_supertrend(
    df: pd.DataFrame,
    period: int = config.SUPERTREND_PERIOD,
    multiplier: float = config.SUPERTREND_MULTIPLIER,
) -> Dict[str, pd.Series]:
    """
    Supertrend indicator.
    Returns dict with 'supertrend' values and 'direction' (+1 = bullish, -1 = bearish).
    """
    atr = calculate_atr(df, period)
    hl2 = (df["High"] + df["Low"]) / 2

    upper_band = hl2 + multiplier * atr
    lower_band = hl2 - multiplier * atr

    supertrend = pd.Series(index=df.index, dtype=float)
    direction = pd.Series(index=df.index, dtype=int)

    for i in range(1, len(df)):
        prev_upper = upper_band.iloc[i - 1]
        prev_lower = lower_band.iloc[i - 1]
        prev_close = df["Close"].iloc[i - 1]

        upper_band.iloc[i] = (
            upper_band.iloc[i]
            if upper_band.iloc[i] < prev_upper or prev_close > prev_upper
            else prev_upper
        )
        lower_band.iloc[i] = (
            lower_band.iloc[i]
            if lower_band.iloc[i] > prev_lower or prev_close < prev_lower
            else prev_lower
        )

        if i == 1:
            supertrend.iloc[i] = upper_band.iloc[i]
            direction.iloc[i] = -1
        elif supertrend.iloc[i - 1] == prev_upper:
            if df["Close"].iloc[i] <= upper_band.iloc[i]:
                supertrend.iloc[i] = upper_band.iloc[i]
                direction.iloc[i] = -1
            else:
                supertrend.iloc[i] = lower_band.iloc[i]
                direction.iloc[i] = 1
        else:
            if df["Close"].iloc[i] >= lower_band.iloc[i]:
                supertrend.iloc[i] = lower_band.iloc[i]
                direction.iloc[i] = 1
            else:
                supertrend.iloc[i] = upper_band.iloc[i]
                direction.iloc[i] = -1

    return {"supertrend": supertrend, "direction": direction}


def detect_volume_spike(
    volume: pd.Series,
    lookback: int = 20,
    threshold: float = config.VOLUME_SPIKE_MULTIPLIER,
) -> pd.Series:
    """Return True where volume is above threshold × rolling average."""
    avg_vol = volume.rolling(lookback).mean()
    return volume > (avg_vol * threshold)


def _safe_round(val, decimals: int = 2):
    """Return rounded float or None if value is NaN."""
    if pd.isna(val):
        return None
    return round(float(val), decimals)


def _safe_direction(val):
    """Return True/False for supertrend direction or None if NaN."""
    if pd.isna(val):
        return None
    return int(val) == 1


def calculate_all(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Master function — computes every indicator and returns a flat dict.
    All scalar values are taken from the *latest* candle.
    """
    if df.empty or len(df) < 30:
        logger.warning("Not enough candle data to compute indicators")
        return {}

    close = df["Close"]

    rsi = calculate_rsi(close)
    macd_data = calculate_macd(close)
    ema9 = calculate_ema(close, config.EMA_SHORT)
    ema21 = calculate_ema(close, config.EMA_MID)
    ema50 = calculate_ema(close, config.EMA_LONG)
    bb = calculate_bollinger_bands(close)
    atr = calculate_atr(df)
    adx_data = calculate_adx(df)
    st_data = calculate_supertrend(df)
    vol_spike = detect_volume_spike(df["Volume"])

    # VWAP only if intraday (skip for daily candles)
    try:
        vwap = calculate_vwap(df)
    except Exception:
        vwap = close  # fallback

    latest = -1  # index of most recent candle
    prev = -2

    indicators: Dict[str, Any] = {
        # RSI
        "rsi": round(float(rsi.iloc[latest]), 2),
        "rsi_overbought": float(rsi.iloc[latest]) > config.RSI_OVERBOUGHT,
        "rsi_oversold": float(rsi.iloc[latest]) < config.RSI_OVERSOLD,
        # MACD
        "macd": round(float(macd_data["macd"].iloc[latest]), 4),
        "macd_signal": round(float(macd_data["signal"].iloc[latest]), 4),
        "macd_histogram": round(float(macd_data["histogram"].iloc[latest]), 4),
        "macd_bullish_cross": (
            float(macd_data["macd"].iloc[latest]) > float(macd_data["signal"].iloc[latest])
            and float(macd_data["macd"].iloc[prev]) <= float(macd_data["signal"].iloc[prev])
        ),
        "macd_bearish_cross": (
            float(macd_data["macd"].iloc[latest]) < float(macd_data["signal"].iloc[latest])
            and float(macd_data["macd"].iloc[prev]) >= float(macd_data["signal"].iloc[prev])
        ),
        # EMA
        "ema9": round(float(ema9.iloc[latest]), 2),
        "ema21": round(float(ema21.iloc[latest]), 2),
        "ema50": round(float(ema50.iloc[latest]), 2),
        "ema9_above_ema21": float(ema9.iloc[latest]) > float(ema21.iloc[latest]),
        "ema21_above_ema50": float(ema21.iloc[latest]) > float(ema50.iloc[latest]),
        "ema_golden_cross": (
            float(ema9.iloc[latest]) > float(ema21.iloc[latest])
            and float(ema9.iloc[prev]) <= float(ema21.iloc[prev])
        ),
        "ema_death_cross": (
            float(ema9.iloc[latest]) < float(ema21.iloc[latest])
            and float(ema9.iloc[prev]) >= float(ema21.iloc[prev])
        ),
        # VWAP
        "vwap": round(float(vwap.iloc[latest]), 2),
        "price_above_vwap": float(close.iloc[latest]) > float(vwap.iloc[latest]),
        # Bollinger Bands
        "bb_upper": round(float(bb["upper"].iloc[latest]), 2),
        "bb_middle": round(float(bb["middle"].iloc[latest]), 2),
        "bb_lower": round(float(bb["lower"].iloc[latest]), 2),
        "bb_bandwidth": round(float(bb["bandwidth"].iloc[latest]), 4),
        "bb_squeeze": float(bb["bandwidth"].iloc[latest]) < 0.05,
        "price_near_bb_upper": float(close.iloc[latest]) >= float(bb["upper"].iloc[latest]) * 0.99,
        "price_near_bb_lower": float(close.iloc[latest]) <= float(bb["lower"].iloc[latest]) * 1.01,
        # ATR
        "atr": round(float(atr.iloc[latest]), 2),
        # ADX
        "adx": round(float(adx_data["adx"].iloc[latest]), 2),
        "plus_di": round(float(adx_data["plus_di"].iloc[latest]), 2),
        "minus_di": round(float(adx_data["minus_di"].iloc[latest]), 2),
        "is_trending": float(adx_data["adx"].iloc[latest]) > config.ADX_TREND_THRESHOLD,
        "trend_bullish": (
            float(adx_data["plus_di"].iloc[latest]) > float(adx_data["minus_di"].iloc[latest])
        ),
        # Supertrend — extract values first to simplify NaN checks
        "supertrend": _safe_round(st_data["supertrend"].iloc[latest]),
        "supertrend_bullish": _safe_direction(st_data["direction"].iloc[latest]),
        # Volume
        "volume": int(df["Volume"].iloc[latest]),
        "avg_volume": int(df["Volume"].rolling(20).mean().iloc[latest]),
        "volume_spike": bool(vol_spike.iloc[latest]),
        # Current price
        "close": round(float(close.iloc[latest]), 2),
        "open": round(float(df["Open"].iloc[latest]), 2),
        "high": round(float(df["High"].iloc[latest]), 2),
        "low": round(float(df["Low"].iloc[latest]), 2),
    }

    return indicators
