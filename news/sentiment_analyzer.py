"""
news/sentiment_analyzer.py
Analyze news sentiment using DeepSeek AI.
Caches results to minimise API calls.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Dict, List, Optional

from loguru import logger

import config
from ai.utils import strip_markdown_fences


# ── In-memory sentiment cache ──────────────────────────────────────────────────

_sentiment_cache: Dict[str, dict] = {}
_CACHE_TTL = 3600  # 1 hour


def _make_key(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


# ── DeepSeek client (lazy) ─────────────────────────────────────────────────────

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
        except Exception as exc:
            logger.error(f"Failed to initialise DeepSeek client: {exc}")
    return _client


# ── Single article sentiment ───────────────────────────────────────────────────

def analyze_sentiment(title: str, description: str = "") -> Dict:
    """
    Analyse sentiment for a single news item.
    Returns: {sentiment: Positive|Negative|Neutral, score: float [-1,1], reasoning: str}
    """
    text = f"{title}. {description}".strip()
    cache_key = _make_key(text[:200])

    if cache_key in _sentiment_cache:
        age = time.time() - _sentiment_cache[cache_key]["ts"]
        if age < _CACHE_TTL:
            return _sentiment_cache[cache_key]["data"]

    client = _get_client()
    if client is None:
        return _fallback_sentiment(title)

    prompt = (
        "You are a financial news sentiment analyser for Indian stock markets.\n"
        "Analyse the following news headline and description.\n"
        "Respond with ONLY valid JSON (no markdown, no explanation) in this format:\n"
        '{"sentiment": "Positive"|"Negative"|"Neutral", "score": <float -1 to 1>, '
        '"reasoning": "<one sentence>"}\n\n'
        f"Headline: {title}\n"
        f"Description: {description[:300]}"
    )

    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=config.DEEPSEEK_MODEL_FAST,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=150,
                temperature=0.1,
            )
            raw = response.choices[0].message.content.strip()
            raw = strip_markdown_fences(raw)
            result = json.loads(raw)
            result["score"] = max(-1.0, min(1.0, float(result.get("score", 0))))
            _sentiment_cache[cache_key] = {"ts": time.time(), "data": result}
            return result
        except Exception as exc:
            wait = 2 ** attempt
            logger.warning(f"Sentiment attempt {attempt + 1} failed: {exc}. Retrying in {wait}s")
            time.sleep(wait)

    fallback = _fallback_sentiment(title)
    _sentiment_cache[cache_key] = {"ts": time.time(), "data": fallback}
    return fallback


def _fallback_sentiment(text: str) -> Dict:
    """Rule-based fallback when API is unavailable."""
    positive_words = {
        "profit", "growth", "surge", "rally", "gain", "beat", "record",
        "strong", "positive", "upgrade", "buy", "outperform", "dividend",
    }
    negative_words = {
        "loss", "fall", "decline", "crash", "miss", "weak", "downgrade",
        "sell", "underperform", "cut", "warning", "risk", "concern",
    }
    lower = text.lower()
    pos = sum(1 for w in positive_words if w in lower)
    neg = sum(1 for w in negative_words if w in lower)
    if pos > neg:
        return {"sentiment": "Positive", "score": min(0.8, pos * 0.2), "reasoning": "Keyword-based positive"}
    elif neg > pos:
        return {"sentiment": "Negative", "score": max(-0.8, -neg * 0.2), "reasoning": "Keyword-based negative"}
    return {"sentiment": "Neutral", "score": 0.0, "reasoning": "No strong signal detected"}


# ── Batch processing ───────────────────────────────────────────────────────────

def analyze_batch(articles: List[Dict], delay: float = 0.5) -> List[Dict]:
    """
    Analyse sentiment for a list of news articles.
    Each article dict must have 'title' (required) and optionally 'description'.
    Returns the input list with an added 'sentiment_data' key.
    """
    enriched = []
    for article in articles:
        sentiment = analyze_sentiment(
            article.get("title", ""),
            article.get("description", ""),
        )
        enriched.append({**article, "sentiment_data": sentiment})
        time.sleep(delay)
    return enriched


def aggregate_sentiment(sentiments: List[Dict]) -> Dict:
    """
    Aggregate multiple sentiment results into a single summary.
    Returns: {overall: Positive|Negative|Neutral, avg_score: float, count: int}
    """
    if not sentiments:
        return {"overall": "Neutral", "avg_score": 0.0, "count": 0}

    scores = [s.get("score", 0.0) for s in sentiments]
    avg = sum(scores) / len(scores)

    if avg > 0.1:
        label = "Positive"
    elif avg < -0.1:
        label = "Negative"
    else:
        label = "Neutral"

    return {"overall": label, "avg_score": round(avg, 3), "count": len(sentiments)}
