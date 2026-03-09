"""
ai/gemini_engine.py
Google Gemini integration for visual chart analysis.
Uses the google-generativeai package with gemini-2.0-flash (free tier).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, Optional

from loguru import logger

import config
from ai.utils import strip_markdown_fences


# ── Lazy model ─────────────────────────────────────────────────────────────────

_model = None


def _get_model():
    global _model
    if _model is None:
        try:
            import google.generativeai as genai  # type: ignore
            genai.configure(api_key=config.GEMINI_API_KEY)
            _model = genai.GenerativeModel(config.GEMINI_MODEL)
            logger.info(f"Gemini model initialised: {config.GEMINI_MODEL}")
        except Exception as exc:
            logger.error(f"Gemini init failed: {exc}")
    return _model


# ── Visual chart analysis ──────────────────────────────────────────────────────

_CHART_PROMPT = (
    "You are an expert technical analyst specialising in Indian stock markets.\n"
    "Analyse this {symbol} candlestick chart image and respond with ONLY valid JSON "
    "(no markdown, no explanation):\n"
    '{"trend": "bullish"|"bearish"|"sideways", '
    '"patterns": ["<detected pattern 1>", ...], '
    '"support_levels": [<float>, ...], '
    '"resistance_levels": [<float>, ...], '
    '"breakout_potential": "yes"|"no"|"maybe", '
    '"confidence": <0-100>, '
    '"analysis": "<2 sentence summary>"}'
)


def analyze_chart(chart_path: str, symbol: str = "STOCK") -> Optional[Dict]:
    """
    Send a candlestick chart image to Gemini for visual pattern analysis.
    Returns parsed dict or None on failure.
    """
    model = _get_model()
    if model is None:
        logger.warning("Gemini model not available — skipping visual analysis")
        return None

    chart_file = Path(chart_path)
    if not chart_file.exists():
        logger.warning(f"Chart image not found: {chart_path}")
        return None

    try:
        import google.generativeai as genai  # type: ignore

        image_part = {
            "mime_type": "image/png",
            "data": chart_file.read_bytes(),
        }
        prompt = _CHART_PROMPT.format(symbol=symbol)

        for attempt in range(3):
            try:
                response = model.generate_content([prompt, image_part])
                raw = response.text.strip()
                raw = strip_markdown_fences(raw)
                result = json.loads(raw)
                result["confidence"] = max(0, min(100, int(result.get("confidence", 50))))
                logger.info(
                    f"Gemini [{symbol}]: trend={result.get('trend')} conf={result.get('confidence')}"
                )
                return result
            except json.JSONDecodeError as exc:
                logger.warning(f"Gemini JSON parse error (attempt {attempt+1}): {exc}")
            except Exception as exc:
                wait = 2 ** attempt
                logger.warning(f"Gemini API error (attempt {attempt+1}): {exc}. Retry in {wait}s")
                time.sleep(wait)

        logger.error(f"Gemini analysis failed for {symbol}")
        return None
    except Exception as exc:
        logger.error(f"analyze_chart({symbol}): {exc}")
        return None


def quick_text_analysis(symbol: str, price_summary: str) -> Optional[Dict]:
    """
    Text-only Gemini analysis when no chart image is available.
    """
    model = _get_model()
    if model is None:
        return None

    prompt = (
        f"You are a technical analyst. For the stock {symbol}, given this price summary:\n"
        f"{price_summary}\n\n"
        "Respond with ONLY valid JSON:\n"
        '{"trend": "bullish"|"bearish"|"sideways", '
        '"confidence": <0-100>, '
        '"analysis": "<1 sentence>"}'
    )
    try:
        response = model.generate_content(prompt)
        raw = response.text.strip()
        raw = strip_markdown_fences(raw)
        return json.loads(raw)
    except Exception as exc:
        logger.error(f"quick_text_analysis({symbol}): {exc}")
        return None
