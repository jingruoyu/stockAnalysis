from mcp.server.fastmcp import FastMCP
from datetime import datetime
from typing import Optional, List, Tuple, Dict, Any
from src.tools import (
    get_price_history,
    get_news,
    build_analysis_payload,
    fetch_batch_analysis,
    get_sector_info,
    get_sector_news,
    get_sector_history,
    get_sector_constituents,
    build_sector_analysis_payload,
    get_sector_rankings,
    discover_market_symbols,
    detect_sector_opportunities,
    fetch_market_wide_analysis,
    fetch_broad_market_news,
)
from src.database.core import save_analysis_result, save_sector_analysis_result, create_run, open_db, init_db
from src.database.core import save_market_news_result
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
def discover_symbols_for_scan(
    include_a_share: bool = True,
    include_us: bool = True,
    include_hk: bool = True,
    max_symbols_per_market: int = 80,
) -> Dict[str, Any]:
    """Discover active symbols from broad markets, not limited by config.json."""
    return discover_market_symbols(
        include_a_share=include_a_share,
        include_us=include_us,
        include_hk=include_hk,
        max_symbols_per_market=max_symbols_per_market,
    )


@mcp.tool()
def scan_sector_opportunities(
    categories: Optional[List[str]] = None,
    top_n: int = 20,
    history_days: int = 60,
    volatility_days: int = 20,
    bullish_threshold: float = 2.0,
    volatility_threshold: float = 3.2,
) -> Dict[str, Any]:
    """Scan for potential bullish or high-volatility sectors across industry/concept boards."""
    return detect_sector_opportunities(
        categories=categories,
        top_n=top_n,
        history_days=history_days,
        volatility_days=volatility_days,
        bullish_threshold=bullish_threshold,
        volatility_threshold=volatility_threshold,
    )


@mcp.tool()
def fetch_market_news_broad(
    target_date: Optional[str] = None,
    days_lookback: int = 3,
    categories: Optional[List[str]] = None,
    max_items_per_category: int = 40,
) -> Dict[str, Any]:
    """Fetch broad macro/market news from multiple categories (Finnhub)."""
    return fetch_broad_market_news(
        target_date=target_date,
        days_lookback=days_lookback,
        categories=categories,
        max_items_per_category=max_items_per_category,
    )


@mcp.tool()
def fetch_market_wide_bundle(
    include_a_share: bool = True,
    include_us: bool = True,
    include_hk: bool = True,
    max_symbols_per_market: int = 80,
    days: int = 60,
    news_days_lookback: int = 5,
    max_workers: int = 6,
    sector_top_n: int = 25,
    include_sector_scan: bool = True,
    include_market_news: bool = True,
) -> Dict[str, Any]:
    """One-call large bundle: dynamic symbol discovery + price/news + sector opportunities."""
    base_targets = _default_targets(symbol=None, market=None)
    return fetch_market_wide_analysis(
        manual_targets=base_targets,
        include_a_share=include_a_share,
        include_us=include_us,
        include_hk=include_hk,
        max_symbols_per_market=max_symbols_per_market,
        days=days,
        news_days_lookback=news_days_lookback,
        max_workers=max_workers,
        sector_top_n=sector_top_n,
        include_sector_scan=include_sector_scan,
        include_market_news=include_market_news,
    )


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
    history_days: int = 60,
    include_history: bool = True,
    include_constituents: bool = True,
    constituents_limit: int = 50,
) -> list:
    """Fetch sector info + news (+ optional history/constituents) for configured sectors or a single sector."""
    targets = _default_sectors(sector)
    results = []
    for name in targets:
        info = get_sector_info(name, category=category)
        news = get_sector_news(name, category=category, target_date=target_date, days_lookback=days_lookback)

        history = None
        if include_history:
            history = get_sector_history(name, category=category, days=history_days, end_date=target_date)

        constituents = None
        if include_constituents:
            constituents = get_sector_constituents(name, category=category, limit=constituents_limit)

        results.append(
            {
                "sector": info.get("sector"),
                "info": info,
                "history": history,
                "news": news,
                "constituents": constituents,
                "bundle": build_sector_analysis_payload(
                    sector_name=name,
                    category=category,
                    target_date=target_date,
                    history_days=history_days,
                    news_days_lookback=days_lookback,
                    constituents_limit=constituents_limit,
                    include_constituents=include_constituents,
                ),
            }
        )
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
    sector_price_rows: Optional[List[Dict[str, Any]]] = None,
    constituents: Optional[List[Dict[str, Any]]] = None,
    rankings: Optional[List[Dict[str, Any]]] = None,
    db_path: str = "data/stock_analysis.db",
    run_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Save a sector prediction and related news (+ optional sector history/constituents/rankings) into SQLite."""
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
        sector_price_rows=sector_price_rows,
        constituents=constituents,
        rankings=rankings,
    )


@mcp.tool()
def fetch_and_save_sector_bundle(
    sector: Optional[str] = None,
    category: Optional[str] = None,
    target_date: Optional[str] = None,
    days_lookback: int = 3,
    history_days: int = 60,
    include_constituents: bool = True,
    constituents_limit: int = 50,
    include_rankings: bool = True,
    rankings_top_n: int = 20,
    db_path: str = "data/stock_analysis.db",
    run_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Recommended: fetch full sector bundle and persist everything into SQLite.

    Writes: sectors, sector_news, sector_price_daily, sector_constituents, sector_rankings.
    Also returns the fetched bundle for downstream LLM usage.
    """
    targets = _default_sectors(sector)
    results: List[Dict[str, Any]] = []

    active_run_id = run_id
    if not active_run_id:
        conn = open_db(db_path)
        try:
            init_db(conn)
            conn.execute("BEGIN IMMEDIATE;")
            active_run_id = create_run(conn, None, target_date)
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    for name in targets:
        bundle = build_sector_analysis_payload(
            sector_name=name,
            category=category,
            target_date=target_date,
            history_days=history_days,
            news_days_lookback=days_lookback,
            constituents_limit=constituents_limit,
            include_constituents=include_constituents,
        )

        sector_meta = bundle.get("sector") or {}
        sector_name_final = sector_meta.get("name") or name
        sector_code = sector_meta.get("code")
        sector_category = sector_meta.get("category") or category
        sector_source = sector_meta.get("source")

        sector_price_rows = (bundle.get("history") or {}).get("records")
        constituents_items = (bundle.get("constituents") or {}).get("items") if include_constituents else []

        rankings_items = None
        if include_rankings:
            cat_for_rank = "concept" if str(sector_category).lower().startswith("con") else "industry"
            rank = get_sector_rankings(category=cat_for_rank, top_n=rankings_top_n)
            rankings_items = (rank.get("gainers") or []) + (rank.get("losers") or [])

        save_result = save_sector_analysis_result(
            db_path=db_path,
            sector_name=sector_name_final,
            sector_code=sector_code,
            category=sector_category,
            source=sector_source,
            run_at=None,
            ref_date=target_date,
            news=bundle.get("news"),
            prediction=None,
            run_id=active_run_id,
            updated_at=datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            sector_price_rows=sector_price_rows,
            constituents=constituents_items,
            rankings=rankings_items,
        )

        results.append({
            "ok": bool(save_result.get("ok")),
            "run_id": save_result.get("run_id"),
            "sector_id": save_result.get("sector_id"),
            "sector": sector_meta,
            "saved": save_result,
            "bundle": bundle,
        })

    return results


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


@mcp.tool()
def fetch_market_news(
    category: str = "general",
    target_date: Optional[str] = None,
    days_lookback: int = 3,
    max_items: int = 50,
) -> List[Dict[str, Any]]:
    """Fetch market news (Finnhub) and apply date filtering.

    Requires FINNHUB_API_KEY (from secrets.json or env var).
    """
    from datetime import timedelta
    from src.market.finnhub_client import fetch_market_news as finnhub_market_news

    end_dt = datetime.now()
    if target_date:
        try:
            end_dt = datetime.strptime(target_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
        except Exception:
            pass
    start_dt = (end_dt - timedelta(days=int(days_lookback))).replace(hour=0, minute=0, second=0)

    def in_range(ts: str) -> bool:
        if not ts:
            return False
        try:
            clean = ts.strip()
            if len(clean) >= 19:
                pub_dt = datetime.strptime(clean[:19], "%Y-%m-%d %H:%M:%S")
            else:
                pub_dt = datetime.strptime(clean[:10], "%Y-%m-%d")
            return start_dt <= pub_dt <= end_dt
        except Exception:
            return False

    items = finnhub_market_news(category=category) or []
    filtered = [x for x in items if in_range(x.get("publish_time", ""))]
    return filtered[: max(1, int(max_items))]


@mcp.tool()
def fetch_and_save_market_news(
    category: str = "general",
    ref_date: Optional[str] = None,
    days_lookback: int = 3,
    max_items: int = 50,
    db_path: str = "data/stock_analysis.db",
    run_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Fetch market news (Finnhub) and persist into SQLite news table."""
    items = fetch_market_news(category=category, target_date=ref_date, days_lookback=days_lookback, max_items=max_items)
    return save_market_news_result(db_path=db_path, items=items, ref_date=ref_date, run_id=run_id)


@mcp.tool()
def save_market_news_to_sqlite(
    items: List[Dict[str, Any]],
    ref_date: Optional[str] = None,
    run_at: Optional[str] = None,
    db_path: str = "data/stock_analysis.db",
    run_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Save market news items (optionally already scored by the calling LLM) into SQLite.

    Expected item keys (best effort): title, summary, publish_time, url, source,
    optional: impact_score, impact_reasoning, model_name.
    """
    return save_market_news_result(
        db_path=db_path,
        items=items or [],
        run_at=run_at,
        ref_date=ref_date,
        run_id=run_id,
    )


@mcp.tool()
def fetch_and_save_symbol_news(
    symbol: str,
    market: str,
    ref_date: Optional[str] = None,
    days_lookback: int = 3,
    db_path: str = "data/stock_analysis.db",
    run_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Fetch company news and persist into SQLite.

    Note: impact scoring should be performed by the calling LLM and passed in via `save_analysis_result_to_sqlite`.
    """
    items = get_news(symbol, market, target_date=ref_date, days_lookback=days_lookback, fetch_full_content=False)
    return save_analysis_result(
        db_path=db_path,
        symbol=symbol,
        market=market,
        run_at=None,
        ref_date=ref_date,
        price_rows=None,
        news=items,
        news_sentiments=None,
        prediction=None,
        run_id=run_id,
    )


@mcp.tool()
def fetch_and_save_sector_news(
    sector_name: str,
    category: Optional[str] = None,
    ref_date: Optional[str] = None,
    days_lookback: int = 3,
    db_path: str = "data/stock_analysis.db",
    run_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Fetch sector news and persist into SQLite sector_news.

    Note: impact scoring should be performed by the calling LLM and passed in via `save_sector_prediction`.
    """
    info = get_sector_info(sector_name, category=category)
    sector_meta = info.get("sector") or {}
    items = get_sector_news(sector_name, category=category, target_date=ref_date, days_lookback=days_lookback)
    return save_sector_analysis_result(
        db_path=db_path,
        sector_name=sector_meta.get("name") or sector_name,
        sector_code=sector_meta.get("code"),
        category=sector_meta.get("category") or category,
        source=sector_meta.get("source"),
        run_at=None,
        ref_date=ref_date,
        news=items,
        prediction=None,
        run_id=run_id,
        updated_at=datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    )

if __name__ == "__main__":
    mcp.run()
