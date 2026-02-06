from mcp.server.fastmcp import FastMCP
from typing import Optional, List, Tuple, Dict, Any
from src.tools import (
    get_price_history,
    get_news,
    build_analysis_payload,
    fetch_batch_analysis,
    get_sector_info,
    get_sector_news,
)
from src.database.core import save_analysis_result, save_sector_analysis_result, create_run, open_db, init_db
from src.config import STOCKS_A_SHARE, STOCKS_US_HK, FOCUS_SECTORS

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


def _default_sectors(sector: Optional[str]) -> List[str]:
    if sector:
        return [sector]
    return list(FOCUS_SECTORS)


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
    """Bundle price + news for downstream LLM use. If no symbol provided, uses defaults from config. Uses concurrency."""
    targets = _default_targets(symbol, market)
    # Use the new batch fetching capability
    return fetch_batch_analysis(targets, days=days, days_lookback=days_lookback)


@mcp.tool()
def save_analysis_result_to_sqlite(
    symbol: str,

    market: str,
    run_at: Optional[str] = None,
    ref_date: Optional[str] = None,
    price_rows: Optional[List[Dict[str, Any]]] = None,
    news: Optional[List[Dict[str, Any]]] = None,
    news_sentiments: Optional[List[Dict[str, Any]]] = None,
    prediction: Optional[Dict[str, Any]] = None,
    db_path: str = "data/stock_analysis.db",
    run_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Save one symbol's analysis result into SQLite.

    Parameters:
    - symbol, market: target symbol and market.
    - run_at, ref_date: optional timestamps for grouping.
    - price_rows: list of OHLCV rows (keys: Date, Open, High, Low, Close, Volume).
    - news: list of news items; can include impact_score and impact_reasoning.
    - news_sentiments: list of per-news sentiment items. Each item must include news_index
      referencing the index in the news list.
    - prediction: dict containing predicted_range, trend_label, prediction_text, model_name.
    - db_path: sqlite file path.
    """
    return save_analysis_result(
        db_path=db_path,
        symbol=symbol,
        market=market,
        run_at=run_at,
        ref_date=ref_date,
        price_rows=price_rows,
        news=news,
        news_sentiments=news_sentiments,
        prediction=prediction,
        run_id=run_id,
    )


@mcp.tool()
def fetch_sector_analysis(
    sector: Optional[str] = None,
    category: Optional[str] = None,
    target_date: Optional[str] = None,
    days_lookback: int = 3,
) -> list:
    """Fetch sector info + news for configured sectors or a single sector."""
    targets = _default_sectors(sector)
    results = []
    for name in targets:
        info = get_sector_info(name, category=category)
        news = get_sector_news(name, category=category, target_date=target_date, days_lookback=days_lookback)
        results.append({
            "sector": info.get("sector"),
            "info": info,
            "news": news,
        })
    return results


@mcp.tool()
def save_sector_prediction(
    sector_name: str,
    sector_code: Optional[str] = None,
    category: Optional[str] = None,
    source: Optional[str] = None,
    run_at: Optional[str] = None,
    ref_date: Optional[str] = None,
    news: Optional[List[Dict[str, Any]]] = None,
    prediction: Optional[Dict[str, Any]] = None,
    db_path: str = "data/stock_analysis.db",
    run_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Save a sector prediction and related news into SQLite."""
    return save_sector_analysis_result(
        db_path=db_path,
        sector_name=sector_name,
        sector_code=sector_code,
        category=category,
        source=source,
        run_at=run_at,
        ref_date=ref_date,
        news=news,
        prediction=prediction,
        run_id=run_id,
    )


@mcp.tool()
def create_run_id(ref_date: Optional[str] = None, run_at: Optional[str] = None, db_path: str = "data/stock_analysis.db") -> Dict[str, Any]:
    """Create a run record and return run_id for batch inserts."""
    conn = open_db(db_path)
    try:
        from src.database.core import init_db

        init_db(conn)

        conn.execute("BEGIN IMMEDIATE;")
        run_id = create_run(conn, run_at, ref_date)
        conn.execute("COMMIT;")
        return {"ok": True, "run_id": run_id}
    except Exception as exc:
        conn.execute("ROLLBACK;")
        return {"ok": False, "error": str(exc)}
    finally:
        conn.close()

if __name__ == "__main__":
    mcp.run()
