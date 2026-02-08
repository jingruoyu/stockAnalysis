from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
import logging
import requests

from src.config import FINNHUB_API_KEY
from src.utils.retry import retry_with_backoff

logger = logging.getLogger(__name__)

_FINNHUB_BASE = "https://finnhub.io/api/v1"


def _has_key() -> bool:
    return bool(FINNHUB_API_KEY)


def _to_date_str(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d")


def _normalize_item(item: Dict[str, Any]) -> Dict[str, Any]:
    # Finnhub fields commonly: datetime (unix seconds), headline, summary, url, source, category, related
    ts = item.get("datetime")
    publish_time = ""
    if ts:
        try:
            publish_time = datetime.utcfromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            publish_time = ""

    title = (item.get("headline") or item.get("title") or "").strip()
    summary = (item.get("summary") or "").strip()

    return {
        "title": title,
        "summary": summary,
        "publish_time": publish_time,
        "url": (item.get("url") or "").strip(),
        "source": "finnhub",
        "raw": item,
    }


@retry_with_backoff(retries=3, backoff_in_seconds=2)
def fetch_company_news(symbol: str, start_date: datetime, end_date: datetime) -> List[Dict[str, Any]]:
    """Fetch company news from Finnhub.

    Requires FINNHUB_API_KEY.
    API: /company-news?symbol=...&from=YYYY-MM-DD&to=YYYY-MM-DD&token=...
    """
    if not _has_key():
        return []

    params = {
        "symbol": symbol,
        "from": _to_date_str(start_date),
        "to": _to_date_str(end_date),
        "token": FINNHUB_API_KEY,
    }

    try:
        resp = requests.get(f"{_FINNHUB_BASE}/company-news", params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json() or []
        if not isinstance(data, list):
            return []
        return [_normalize_item(x) for x in data if isinstance(x, dict)]
    except Exception as exc:
        logger.warning(f"Finnhub company-news failed for {symbol}: {exc}")
        return []


@retry_with_backoff(retries=3, backoff_in_seconds=2)
def fetch_market_news(category: str = "general") -> List[Dict[str, Any]]:
    """Fetch market news from Finnhub.

    API: /news?category=general&token=...
    """
    if not _has_key():
        return []

    params = {"category": category or "general", "token": FINNHUB_API_KEY}
    try:
        resp = requests.get(f"{_FINNHUB_BASE}/news", params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json() or []
        if not isinstance(data, list):
            return []
        return [_normalize_item(x) for x in data if isinstance(x, dict)]
    except Exception as exc:
        logger.warning(f"Finnhub market-news failed: {exc}")
        return []


def is_enabled() -> bool:
    return _has_key()
