from mcp.server.fastmcp import FastMCP
from typing import Optional, List, Tuple
from src.tools import get_price_history, get_news, build_analysis_payload
from src.steps import SKILL_STEPS
from src.config import STOCKS_A_SHARE, STOCKS_US_HK

mcp = FastMCP("stock-analysis-agent")


def _default_targets(symbol: Optional[str], market: Optional[str]) -> List[Tuple[str, str]]:
    """
    Build a list of (symbol, market) pairs. If symbol is provided, return single inferred target.
    If not, use defaults from config for A-share and US/HK lists.
    """
    if symbol:
        return [(symbol, market or "US/HK")]

    targets: List[Tuple[str, str]] = []
    for s in STOCKS_A_SHARE:
        targets.append((s, "A"))
    for s in STOCKS_US_HK:
        targets.append((s, "US/HK"))
    return targets


@mcp.tool()
def describe_skill() -> str:
    """Return the workflow steps (agent skill description) for callers to orchestrate with their own LLM."""
    return "\n".join([f"Step {s['step']}: {s['name']} - {s['description']}" for s in SKILL_STEPS])


@mcp.tool()
def fetch_price_history(symbol: Optional[str] = None, market: Optional[str] = None, days: int = 30, end_date: Optional[str] = None) -> list:
    """Fetch raw price history and 5-day snippet. No LLM involved. If no symbol provided, uses defaults from config."""
    targets = _default_targets(symbol, market)
    return [get_price_history(sym, mkt, days=days, end_date=end_date) for sym, mkt in targets]


@mcp.tool()
def fetch_news(symbol: Optional[str] = None, market: Optional[str] = None, target_date: Optional[str] = None, days_lookback: int = 3, fetch_full_content: bool = False) -> list:
    """Fetch recent news with optional full-text scraping. No LLM involved. If no symbol provided, uses defaults from config."""
    targets = _default_targets(symbol, market)
    results = []
    for sym, mkt in targets:
        items = get_news(sym, mkt, target_date=target_date, days_lookback=days_lookback, fetch_full_content=fetch_full_content)
        results.append({"symbol": sym, "market": mkt, "news": items})
    return results


@mcp.tool()
def fetch_analysis_bundle(symbol: Optional[str] = None, market: Optional[str] = None, target_date: Optional[str] = None, days: int = 30, days_lookback: int = 3, fetch_full_content: bool = False) -> list:
    """Bundle price + news for downstream LLM use. If no symbol provided, uses defaults from config."""
    targets = _default_targets(symbol, market)
    return [
        build_analysis_payload(sym, mkt, target_date=target_date, days=days, days_lookback=days_lookback, fetch_full_content=fetch_full_content)
        for sym, mkt in targets
    ]

if __name__ == "__main__":
    mcp.run()
