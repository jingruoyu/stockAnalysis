from typing import Optional, Dict, Any

from src.tools import build_analysis_payload, build_sector_analysis_payload


def prepare_symbol_context(
    symbol: str,
    market: str,
    target_date: Optional[str] = None,
    price_days: int = 30,
    news_days: int = 3,
    fetch_full_content: bool = False,
) -> Dict[str, Any]:
    """High-level helper to bundle price + news data for downstream LLM usage (no LLM calls here)."""
    return build_analysis_payload(
        symbol=symbol,
        market=market,
        target_date=target_date,
        days=price_days,
        days_lookback=news_days,
        fetch_full_content=fetch_full_content,
    )


def prepare_sector_context(
    sector_name: str,
    category: Optional[str] = None,
    target_date: Optional[str] = None,
    history_days: int = 60,
    news_days: int = 3,
    constituents_limit: int = 50,
    include_constituents: bool = True,
) -> Dict[str, Any]:
    """High-level helper to bundle sector info + history + news for downstream usage."""
    return build_sector_analysis_payload(
        sector_name=sector_name,
        category=category,
        target_date=target_date,
        history_days=history_days,
        news_days_lookback=news_days,
        constituents_limit=constituents_limit,
        include_constituents=include_constituents,
    )
