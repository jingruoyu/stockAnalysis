from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
import pandas as pd

from src.data_loader import get_a_share_price, get_us_hk_price, get_latest_news
from src.utils import fetch_url_content


def _df_to_records(df: Optional[pd.DataFrame]) -> List[Dict[str, Any]]:
    if df is None or df.empty:
        return []
    return df.to_dict(orient="records")


def get_price_history(symbol: str, market: str, days: int = 30, end_date: Optional[str] = None) -> Dict[str, Any]:
    """Fetch price history for a symbol. Returns dict with raw records and a 5-day string snippet."""
    if market == "A":
        df = get_a_share_price(symbol, days=days, end_date=end_date.replace("-", "") if end_date else None)
    else:
        df = get_us_hk_price(symbol, days=days, end_date=end_date)
    records = _df_to_records(df)
    snippet = df.tail(5).to_string() if df is not None and not df.empty else ""
    latest_close = df.iloc[-1]["Close"] if df is not None and not df.empty else None
    return {
        "symbol": symbol,
        "market": market,
        "end_date": end_date or datetime.now().strftime("%Y-%m-%d"),
        "latest_close": latest_close,
        "records": records,
        "recent_prices_text": snippet,
    }


def get_news(symbol: str, market: str, target_date: Optional[str] = None, days_lookback: int = 3, fetch_full_content: bool = False) -> List[Dict[str, Any]]:
    """Fetch news and optionally pull full text for each item."""
    items = get_latest_news(symbol, market, target_date=target_date, days_lookback=days_lookback)
    results = []
    for item in items:
        payload = dict(item)
        if fetch_full_content:
            payload["full_text"] = fetch_url_content(item.get("url", "")) or item.get("summary", "")
        results.append(payload)
    return results


def build_analysis_payload(symbol: str, market: str, target_date: Optional[str] = None, days: int = 30, days_lookback: int = 3, fetch_full_content: bool = False) -> Dict[str, Any]:
    """Bundle price data and news for LLM consumption (LLM not called here)."""
    price = get_price_history(symbol, market, days=days, end_date=target_date)
    news = get_news(symbol, market, target_date=target_date, days_lookback=days_lookback, fetch_full_content=fetch_full_content)
    return {
        "symbol": symbol,
        "market": market,
        "ref_date": target_date or datetime.now().strftime("%Y-%m-%d"),
        "price": price,
        "news": news,
    }
