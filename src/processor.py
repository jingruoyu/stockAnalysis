from typing import Optional, Dict, Any

from src.tools import build_analysis_payload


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
