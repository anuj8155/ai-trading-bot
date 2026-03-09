"""
news/news_impact.py
Score the impact of news on specific stocks.
Categorises: Direct (company-specific) vs Indirect (sector/macro).
"""

from __future__ import annotations

from typing import Dict, List, Optional

from loguru import logger


# ── Sector-to-stock mapping ────────────────────────────────────────────────────

SECTOR_STOCKS: Dict[str, List[str]] = {
    "banking": [
        "HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK", "AXISBANK",
        "BANDHANBNK", "FEDERALBNK", "IDFCFIRSTB",
    ],
    "it": ["TCS", "INFY", "WIPRO", "HCLTECH", "TECHM", "LTIM", "MPHASIS"],
    "pharma": ["SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB", "BIOCON", "AUROPHARMA"],
    "energy": ["RELIANCE", "ONGC", "NTPC", "POWERGRID", "TATAPOWER", "ADANIGREEN"],
    "auto": ["MARUTI", "TATAMOTORS", "M&M", "HEROMOTOCO", "BAJAJ-AUTO", "EICHERMOT"],
    "fmcg": ["HINDUNILVR", "ITC", "NESTLEIND", "BRITANNIA", "DABUR", "MARICO"],
    "metals": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "SAIL", "NMDC"],
    "cement": ["ULTRACEMCO", "SHREECEM", "ACC", "AMBUJACEM", "DALMIACMT"],
    "telecom": ["BHARTIARTL", "IDEA"],
    "finance": ["BAJFINANCE", "BAJAJFINSV", "HDFC", "MUTHOOTFIN", "CHOLAFIN"],
}

# Macro keywords → affected sectors
MACRO_SECTOR_MAP: Dict[str, List[str]] = {
    "RBI rate": ["banking", "finance", "realty"],
    "repo rate": ["banking", "finance"],
    "inflation": ["fmcg", "auto", "banking"],
    "GDP": ["banking", "it", "auto"],
    "oil price": ["energy", "auto", "fmcg"],
    "rupee": ["it", "pharma", "energy"],
    "FII": ["banking", "it"],
    "budget": ["all"],
    "GST": ["fmcg", "auto", "cement"],
}

# High-impact keywords (company-specific)
HIGH_IMPACT_KEYWORDS = [
    "quarterly result", "Q1", "Q2", "Q3", "Q4", "earnings", "revenue",
    "profit", "loss", "acquisition", "merger", "demerger", "dividend",
    "buyback", "rights issue", "IPO", "stake sale", "CEO", "chairman",
    "SEBI", "investigation", "fraud", "FIR",
]

URGENCY_KEYWORDS = [
    "breaking", "alert", "crash", "halt", "circuit", "suspended",
    "arrested", "banned", "emergency",
]


# ── Core scoring logic ─────────────────────────────────────────────────────────

def _symbol_clean(symbol: str) -> str:
    return symbol.upper().replace(".NS", "").replace(".BO", "")


def score_impact(
    article: Dict,
    symbol: str,
    sentiment_score: float = 0.0,
) -> Dict:
    """
    Score the impact of a news article on a specific stock.

    Returns:
        impact_score  : 0–100
        impact_type   : "direct" | "indirect" | "none"
        is_urgent     : bool
        affected_stocks: list
    """
    title = (article.get("title") or "").lower()
    description = (article.get("description") or "").lower()
    text = f"{title} {description}"
    sym = _symbol_clean(symbol)

    # ── Direct impact ──────────────────────────────────────────────────────────
    direct_score = 0
    if sym.lower() in text:
        direct_score += 40
    for kw in HIGH_IMPACT_KEYWORDS:
        if kw.lower() in text:
            direct_score += 10
    direct_score = min(direct_score, 100)

    # ── Indirect / sector impact ───────────────────────────────────────────────
    sector_score = 0
    affected_sector: Optional[str] = None
    for sector, stocks in SECTOR_STOCKS.items():
        if sym in stocks:
            for macro_kw, affected_sectors in MACRO_SECTOR_MAP.items():
                if macro_kw.lower() in text:
                    if "all" in affected_sectors or sector in affected_sectors:
                        sector_score += 25
                        affected_sector = sector
                        break
            break

    # Amplify by absolute sentiment strength
    sentiment_amp = abs(sentiment_score)  # 0–1
    direct_score = min(100, int(direct_score * (1 + sentiment_amp * 0.5)))
    sector_score = min(100, int(sector_score * (1 + sentiment_amp * 0.5)))

    if direct_score > 0:
        impact_type = "direct"
        final_score = direct_score
    elif sector_score > 0:
        impact_type = "indirect"
        final_score = sector_score
    else:
        impact_type = "none"
        final_score = 0

    is_urgent = any(kw in text for kw in URGENCY_KEYWORDS)
    if is_urgent:
        final_score = min(100, final_score + 20)

    # Collect all stocks affected by this news
    affected_stocks: List[str] = []
    if affected_sector:
        affected_stocks = SECTOR_STOCKS.get(affected_sector, [])
    elif direct_score > 0:
        affected_stocks = [sym]

    return {
        "impact_score": final_score,
        "impact_type": impact_type,
        "is_urgent": is_urgent,
        "affected_stocks": affected_stocks,
        "affected_sector": affected_sector,
    }


def filter_relevant_news(
    articles: List[Dict],
    symbol: str,
    min_impact: int = 20,
) -> List[Dict]:
    """
    Filter and sort news articles by relevance to *symbol*.
    Each returned article has an 'impact' key added.
    """
    enriched = []
    for article in articles:
        sentiment_score = article.get("sentiment_data", {}).get("score", 0.0)
        impact = score_impact(article, symbol, sentiment_score)
        if impact["impact_score"] >= min_impact:
            enriched.append({**article, "impact": impact})

    enriched.sort(key=lambda x: x["impact"]["impact_score"], reverse=True)
    return enriched


def get_news_summary_score(articles: List[Dict], symbol: str) -> Dict:
    """
    Return a single aggregated news impact + sentiment score for a symbol.
    Used by the signal generator as the 'news_score' input.
    """
    relevant = filter_relevant_news(articles, symbol)
    if not relevant:
        return {
            "news_score": 50.0,
            "sentiment": "Neutral",
            "avg_sentiment_score": 0.0,
            "article_count": 0,
            "max_impact": 0,
        }

    impacts = [a["impact"]["impact_score"] for a in relevant]
    sentiments = [a.get("sentiment_data", {}).get("score", 0.0) for a in relevant]
    avg_impact = sum(impacts) / len(impacts)
    avg_sent = sum(sentiments) / len(sentiments)

    # news_score: 50 = neutral baseline; shifts up/down with sentiment
    news_score = 50 + avg_sent * 50  # maps [-1,1] → [0,100]

    if avg_sent > 0.1:
        label = "Positive"
    elif avg_sent < -0.1:
        label = "Negative"
    else:
        label = "Neutral"

    return {
        "news_score": round(news_score, 1),
        "sentiment": label,
        "avg_sentiment_score": round(avg_sent, 3),
        "article_count": len(relevant),
        "max_impact": max(impacts),
    }
