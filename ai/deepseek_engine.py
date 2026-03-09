"""
ai/deepseek_engine.py
DeepSeek R1 integration for market analysis and trade signal reasoning.
Uses the OpenAI-compatible DeepSeek API.
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, Optional

from loguru import logger

import config
from ai.utils import strip_markdown_fences


# ── Lazy client ────────────────────────────────────────────────────────────────

_client = None


def _get_client():
    global _client
    if _client is None:
        try:
            from openai import OpenAI
            _client = OpenAI(
                api_key=config.DEEPSEEK_API_KEY,
                base_url=config.DEEPSEEK_BASE_URL,
            )
            logger.info("DeepSeek client initialised")
        except Exception as exc:
            logger.error(f"DeepSeek client init failed: {exc}")
    return _client


# ── Prompt builders ────────────────────────────────────────────────────────────

def _build_analysis_prompt(
    symbol: str,
    indicators: Dict,
    patterns: Dict,
    news_summary: Dict,
    current_price: float,
) -> str:
    return (
        f"You are an expert Indian stock market trader and analyst.\n"
        f"Analyse the following data for {symbol} and provide a trading recommendation.\n\n"
        f"Current Price: ₹{current_price}\n\n"
        f"TECHNICAL INDICATORS:\n"
        f"  RSI(14): {indicators.get('rsi')}\n"
        f"  MACD: {indicators.get('macd')} | Signal: {indicators.get('macd_signal')} | Histogram: {indicators.get('macd_histogram')}\n"
        f"  EMA9: {indicators.get('ema9')} | EMA21: {indicators.get('ema21')} | EMA50: {indicators.get('ema50')}\n"
        f"  VWAP: {indicators.get('vwap')} | Price {'above' if indicators.get('price_above_vwap') else 'below'} VWAP\n"
        f"  Bollinger Bands: Upper={indicators.get('bb_upper')} / Middle={indicators.get('bb_middle')} / Lower={indicators.get('bb_lower')}\n"
        f"  ATR: {indicators.get('atr')} | ADX: {indicators.get('adx')} | Trending: {indicators.get('is_trending')}\n"
        f"  Supertrend: {indicators.get('supertrend')} ({'Bullish' if indicators.get('supertrend_bullish') else 'Bearish'})\n"
        f"  Volume Spike: {indicators.get('volume_spike')}\n\n"
        f"CHART PATTERNS (latest candle):\n"
        f"  Bullish: {patterns.get('bullish_patterns', [])}\n"
        f"  Bearish: {patterns.get('bearish_patterns', [])}\n\n"
        f"NEWS SENTIMENT:\n"
        f"  Overall: {news_summary.get('sentiment', 'Neutral')} (score: {news_summary.get('avg_sentiment_score', 0)})\n"
        f"  Relevant articles: {news_summary.get('article_count', 0)}\n\n"
        "TASK: Provide a trading recommendation as ONLY valid JSON (no markdown) with:\n"
        '{"action": "BUY"|"SELL"|"HOLD", '
        '"confidence": <0-100>, '
        '"entry_price": <float>, '
        '"stop_loss": <float>, '
        '"target_price": <float>, '
        '"reasoning": "<2-3 sentences>", '
        '"delivery_hint": <true|false>, '
        '"delivery_reason": "<reason if delivery_hint is true, else null>"}'
    )


# ── Core analysis function ─────────────────────────────────────────────────────

def analyze(
    symbol: str,
    indicators: Dict,
    patterns: Dict,
    news_summary: Dict,
    current_price: float,
    use_reasoner: bool = False,
) -> Optional[Dict]:
    """
    Send analysis data to DeepSeek and return structured trading signal.
    Returns None if API call fails after retries.
    """
    client = _get_client()
    if client is None:
        logger.error("DeepSeek client not available")
        return None

    model = config.DEEPSEEK_MODEL_REASON if use_reasoner else config.DEEPSEEK_MODEL_FAST
    prompt = _build_analysis_prompt(symbol, indicators, patterns, news_summary, current_price)

    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=400,
                temperature=0.2,
            )
            raw = response.choices[0].message.content.strip()
            raw = strip_markdown_fences(raw)
            result = json.loads(raw)
            result["confidence"] = max(0, min(100, int(result.get("confidence", 50))))
            logger.info(
                f"DeepSeek [{symbol}]: {result.get('action')} @ conf={result.get('confidence')}"
            )
            return result
        except json.JSONDecodeError as exc:
            logger.warning(f"DeepSeek JSON parse error (attempt {attempt+1}): {exc}")
        except Exception as exc:
            wait = 2 ** attempt
            logger.warning(f"DeepSeek API error (attempt {attempt+1}): {exc}. Retry in {wait}s")
            time.sleep(wait)

    logger.error(f"DeepSeek analysis failed for {symbol} after 3 attempts")
    return None


def get_market_outlook(market_indicators: Dict) -> str:
    """
    Ask DeepSeek for a brief overall market outlook (used for strategy selection).
    Returns a string: 'bullish' | 'bearish' | 'sideways' | 'volatile'.
    """
    client = _get_client()
    if client is None:
        return "sideways"

    prompt = (
        "Given these NIFTY 50 market indicators:\n"
        f"{json.dumps(market_indicators, indent=2)}\n\n"
        "Respond with ONE word only: bullish, bearish, sideways, or volatile."
    )
    try:
        response = client.chat.completions.create(
            model=config.DEEPSEEK_MODEL_FAST,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=10,
            temperature=0.0,
        )
        outlook = response.choices[0].message.content.strip().lower()
        if outlook in {"bullish", "bearish", "sideways", "volatile"}:
            return outlook
        return "sideways"
    except Exception as exc:
        logger.error(f"get_market_outlook: {exc}")
        return "sideways"
