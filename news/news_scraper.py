"""
news/news_scraper.py
Fetch financial news from NewsAPI and Google News RSS.
Caches results to avoid duplicate processing.
"""

from __future__ import annotations

import hashlib
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import feedparser
import requests
from loguru import logger

import config


# ── Simple in-memory cache ─────────────────────────────────────────────────────

_news_cache: Dict[str, dict] = {}
_CACHE_TTL_SECONDS = 600  # 10 minutes


def _cache_key(query: str, source: str) -> str:
    return hashlib.md5(f"{source}:{query}".encode()).hexdigest()


def _is_cached(key: str) -> bool:
    if key in _news_cache:
        age = time.time() - _news_cache[key]["ts"]
        return age < _CACHE_TTL_SECONDS
    return False


# ── NewsAPI ────────────────────────────────────────────────────────────────────

def fetch_newsapi(
    query: str,
    api_key: Optional[str] = None,
    page_size: int = 20,
) -> List[Dict]:
    """
    Fetch articles from NewsAPI.org (free tier: 100 req/day).
    Returns list of dicts: title, description, source, published_date, url.
    """
    api_key = api_key or config.NEWS_API_KEY
    if not api_key:
        logger.warning("NEWS_API_KEY not set — skipping NewsAPI fetch")
        return []

    cache_key = _cache_key(query, "newsapi")
    if _is_cached(cache_key):
        logger.debug(f"NewsAPI cache hit for '{query}'")
        return _news_cache[cache_key]["data"]

    url = "https://newsapi.org/v2/everything"
    params = {
        "q": query,
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": page_size,
        "apiKey": api_key,
    }

    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        articles = data.get("articles", [])
        result = [
            {
                "title": a.get("title", ""),
                "description": a.get("description", ""),
                "source": a.get("source", {}).get("name", ""),
                "published_date": a.get("publishedAt", ""),
                "url": a.get("url", ""),
            }
            for a in articles
            if a.get("title")
        ]
        _news_cache[cache_key] = {"ts": time.time(), "data": result}
        logger.info(f"NewsAPI: fetched {len(result)} articles for '{query}'")
        return result
    except Exception as exc:
        logger.error(f"fetch_newsapi('{query}'): {exc}")
        return []


# ── Google News RSS ────────────────────────────────────────────────────────────

def fetch_google_news_rss(
    query: str,
    max_items: int = 20,
) -> List[Dict]:
    """
    Fetch articles from Google News RSS (unlimited, free).
    Returns same structure as fetch_newsapi.
    """
    cache_key = _cache_key(query, "google_rss")
    if _is_cached(cache_key):
        logger.debug(f"Google RSS cache hit for '{query}'")
        return _news_cache[cache_key]["data"]

    encoded_query = requests.utils.quote(query)
    rss_url = (
        f"https://news.google.com/rss/search?q={encoded_query}"
        f"&hl=en-IN&gl=IN&ceid=IN:en"
    )

    try:
        feed = feedparser.parse(rss_url)
        result = []
        for entry in feed.entries[:max_items]:
            result.append(
                {
                    "title": entry.get("title", ""),
                    "description": entry.get("summary", ""),
                    "source": entry.get("source", {}).get("title", "Google News") if hasattr(entry, "source") else "Google News",
                    "published_date": entry.get("published", ""),
                    "url": entry.get("link", ""),
                }
            )
        _news_cache[cache_key] = {"ts": time.time(), "data": result}
        logger.info(f"Google RSS: fetched {len(result)} articles for '{query}'")
        return result
    except Exception as exc:
        logger.error(f"fetch_google_news_rss('{query}'): {exc}")
        return []


# ── Combined fetcher ───────────────────────────────────────────────────────────

_MARKET_KEYWORDS = [
    "NIFTY", "Sensex", "RBI", "NSE", "BSE", "stock market India",
    "Indian market", "Dalal Street",
]

_SECTOR_KEYWORDS = {
    "banking": ["bank", "HDFC", "ICICI", "SBI", "Kotak", "Axis", "RBI rate"],
    "it": ["IT", "TCS", "Infosys", "Wipro", "HCL Tech", "Tech Mahindra"],
    "pharma": ["pharma", "Sun Pharma", "Dr Reddy", "Cipla", "Divi"],
    "energy": ["Reliance", "ONGC", "oil", "natural gas"],
    "auto": ["Maruti", "Tata Motors", "M&M", "Bajaj Auto"],
}


def get_stock_news(symbol: str, max_total: int = 30) -> List[Dict]:
    """
    Fetch all news for a specific stock symbol from both sources.
    Deduplicates by title.
    """
    company_name = symbol.replace(".NS", "").replace(".BO", "")
    seen_titles: set = set()
    combined: List[Dict] = []

    for query in [company_name, f"{company_name} NSE India"]:
        for article in fetch_google_news_rss(query):
            if article["title"] not in seen_titles:
                seen_titles.add(article["title"])
                combined.append(article)

        for article in fetch_newsapi(query):
            if article["title"] not in seen_titles:
                seen_titles.add(article["title"])
                combined.append(article)

    return combined[:max_total]


def get_market_news(max_total: int = 30) -> List[Dict]:
    """Fetch broad Indian market news."""
    seen_titles: set = set()
    combined: List[Dict] = []

    for kw in _MARKET_KEYWORDS[:4]:
        for article in fetch_google_news_rss(kw, max_items=10):
            if article["title"] not in seen_titles:
                seen_titles.add(article["title"])
                combined.append(article)
        if len(combined) >= max_total:
            break

    return combined[:max_total]
