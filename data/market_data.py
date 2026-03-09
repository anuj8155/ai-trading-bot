"""
data/market_data.py
Fetch real-time & historical OHLCV price data.
Sources: yfinance (historical) + Angel One SmartAPI (live).
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import pandas as pd
import yfinance as yf
from loguru import logger

import config


# ── Symbol helpers ─────────────────────────────────────────────────────────────

def to_yf_symbol(symbol: str, exchange: str = "NSE") -> str:
    """Convert bare NSE/BSE symbol to yfinance ticker format."""
    suffix = ".NS" if exchange.upper() == "NSE" else ".BO"
    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return symbol
    return f"{symbol}{suffix}"


def to_angel_symbol(symbol: str) -> str:
    """Strip exchange suffix if present."""
    return symbol.replace(".NS", "").replace(".BO", "")


# ── Historical data via yfinance ───────────────────────────────────────────────

_INTERVAL_MAP: Dict[str, str] = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "30m": "30m",
    "1h": "1h",
    "1d": "1d",
}

_PERIOD_MAP: Dict[str, str] = {
    "1m": "7d",
    "5m": "60d",
    "15m": "60d",
    "30m": "60d",
    "1h": "730d",
    "1d": "2y",
}


def get_historical_data(
    symbol: str,
    interval: str = "5m",
    period: Optional[str] = None,
    n_candles: int = config.CANDLES_TO_FETCH,
) -> pd.DataFrame:
    """
    Download historical OHLCV data for *symbol* using yfinance.

    Returns a DataFrame with columns: Open, High, Low, Close, Volume
    indexed by datetime (IST-aware).
    """
    yf_symbol = to_yf_symbol(symbol)
    yf_interval = _INTERVAL_MAP.get(interval, interval)
    yf_period = period or _PERIOD_MAP.get(interval, "60d")

    try:
        ticker = yf.Ticker(yf_symbol)
        df = ticker.history(period=yf_period, interval=yf_interval)
        if df.empty:
            logger.warning(f"No data returned for {yf_symbol} [{interval}]")
            return pd.DataFrame()

        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df.index = pd.to_datetime(df.index)
        df.sort_index(inplace=True)
        df = df.tail(n_candles)
        logger.debug(f"Fetched {len(df)} candles for {yf_symbol} [{interval}]")
        return df
    except Exception as exc:
        logger.error(f"get_historical_data({symbol}, {interval}): {exc}")
        return pd.DataFrame()


def get_multi_timeframe_data(
    symbol: str,
    timeframes: Optional[List[str]] = None,
) -> Dict[str, pd.DataFrame]:
    """Fetch data for all requested timeframes in one call."""
    timeframes = timeframes or config.TIMEFRAMES
    result: Dict[str, pd.DataFrame] = {}
    for tf in timeframes:
        result[tf] = get_historical_data(symbol, interval=tf)
    return result


# ── Live price via Angel One ───────────────────────────────────────────────────

def get_ltp_angel(
    broker,
    symbol: str,
    token: str,
    exchange: str = "NSE",
) -> Optional[float]:
    """
    Fetch Last Traded Price from Angel One SmartAPI.
    *broker* must be an authenticated AngelOneBroker instance.
    Falls back to yfinance if broker is unavailable.
    """
    if broker is None:
        return _ltp_fallback_yfinance(symbol)
    try:
        ltp_data = broker.smart_api.ltpData(exchange, symbol, token)
        if ltp_data and ltp_data.get("status"):
            return float(ltp_data["data"]["ltp"])
        logger.warning(f"LTP not available for {symbol}, falling back to yfinance")
        return _ltp_fallback_yfinance(symbol)
    except Exception as exc:
        logger.error(f"get_ltp_angel({symbol}): {exc}")
        return _ltp_fallback_yfinance(symbol)


def _ltp_fallback_yfinance(symbol: str) -> Optional[float]:
    """Return the most recent close price from yfinance as LTP fallback."""
    try:
        df = get_historical_data(symbol, interval="1m", n_candles=2)
        if not df.empty:
            return float(df["Close"].iloc[-1])
    except Exception as exc:
        logger.error(f"_ltp_fallback_yfinance({symbol}): {exc}")
    return None


# ── Instrument list helpers ────────────────────────────────────────────────────

def load_instrument_list(broker) -> pd.DataFrame:
    """
    Download and return the Angel One instrument master list as a DataFrame.
    Columns include: token, symbol, name, expiry, strike, lotsize, instrumenttype, exch_seg.
    """
    if broker is None:
        return pd.DataFrame()
    try:
        import requests

        url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        instruments = resp.json()
        df = pd.DataFrame(instruments)
        logger.info(f"Loaded {len(df)} instruments from Angel One master")
        return df
    except Exception as exc:
        logger.error(f"load_instrument_list: {exc}")
        return pd.DataFrame()


def get_angel_token(symbol: str, instruments_df: pd.DataFrame, exchange: str = "NSE") -> Optional[str]:
    """Look up the Angel One token for a given symbol."""
    if instruments_df.empty:
        return None
    mask = (
        (instruments_df["symbol"].str.upper() == symbol.upper())
        & (instruments_df["exch_seg"].str.upper() == exchange.upper())
        & (instruments_df["instrumenttype"].isin(["", "EQ"]))
    )
    matches = instruments_df[mask]
    if matches.empty:
        return None
    return str(matches.iloc[0]["token"])
