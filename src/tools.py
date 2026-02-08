from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
import difflib
import re
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError
import akshare as ak

from src.market.fetcher import get_price_history_cached, get_symbol_news
from src.market.indicators import calculate_technical_indicators
from src.utils.retry import retry_with_backoff

_SECTOR_CATALOG_CACHE = {"ts": None, "items": []}
_SECTOR_CATALOG_TTL_SECONDS = 3600

# Re-exporting _df_to_records to maintain compatibility if needed, though simpler to redefine or import
def _df_to_records(df: Optional[pd.DataFrame]) -> List[Dict[str, Any]]:
    if df is None or df.empty:
        return []
    if 'Date' in df.columns and not pd.api.types.is_string_dtype(df['Date']):
         df = df.copy()
         df['Date'] = df['Date'].astype(str)
    return df.to_dict(orient="records")


def _first_existing_column(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    for col in candidates:
        if col in df.columns:
            return col
    return None


def _normalize_sector_name(name: str) -> str:
    if not name:
        return ""
    cleaned = re.sub(r"\s+", "", name.strip().lower())
    for suffix in ("行业", "板块", "概念", "指数", "主题"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)]
    return cleaned


def _load_sector_catalog(force_refresh: bool = False) -> List[Dict[str, Any]]:
    now_ts = datetime.utcnow().timestamp()
    cached_ts = _SECTOR_CATALOG_CACHE.get("ts")
    if not force_refresh and cached_ts and (now_ts - cached_ts) < _SECTOR_CATALOG_TTL_SECONDS:
        return _SECTOR_CATALOG_CACHE.get("items", [])

    items: List[Dict[str, Any]] = []

    @retry_with_backoff(retries=3, backoff_in_seconds=2)
    def _fetch_industry_catalog_df() -> pd.DataFrame:
        return ak.stock_board_industry_name_em()

    @retry_with_backoff(retries=3, backoff_in_seconds=2)
    def _fetch_concept_catalog_df() -> pd.DataFrame:
        return ak.stock_board_concept_name_em()

    try:
        industry_df = _fetch_industry_catalog_df()
        name_col = _first_existing_column(industry_df, ["板块名称", "行业名称", "板块", "名称"]) or industry_df.columns[0]
        code_col = _first_existing_column(industry_df, ["板块代码", "代码", "板块ID", "id"])
        for _, row in industry_df.iterrows():
            name = str(row.get(name_col, "")).strip()
            if not name:
                continue
            items.append({
                "name": name,
                "code": str(row.get(code_col, "")).strip() if code_col else None,
                "category": "industry",
                "source": "akshare"
            })
    except Exception:
        pass

    try:
        concept_df = _fetch_concept_catalog_df()
        name_col = _first_existing_column(concept_df, ["板块名称", "概念名称", "板块", "名称"]) or concept_df.columns[0]
        code_col = _first_existing_column(concept_df, ["板块代码", "代码", "板块ID", "id"])
        for _, row in concept_df.iterrows():
            name = str(row.get(name_col, "")).strip()
            if not name:
                continue
            items.append({
                "name": name,
                "code": str(row.get(code_col, "")).strip() if code_col else None,
                "category": "concept",
                "source": "akshare"
            })
    except Exception:
        pass

    _SECTOR_CATALOG_CACHE["ts"] = now_ts
    _SECTOR_CATALOG_CACHE["items"] = items
    return items


def _match_sector(name: str, category: Optional[str], catalog: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not catalog:
        return {"name": name, "code": None, "category": category or "unknown", "source": None}

    normalized_target = _normalize_sector_name(name)
    filtered = [item for item in catalog if not category or item.get("category") == category]
    for item in filtered:
        if _normalize_sector_name(item.get("name", "")) == normalized_target:
            return item

    normalized_names = {_normalize_sector_name(item.get("name", "")): item for item in filtered}
    matches = difflib.get_close_matches(normalized_target, list(normalized_names.keys()), n=1, cutoff=0.6)
    if matches:
        return normalized_names[matches[0]]

    return {"name": name, "code": None, "category": category or "unknown", "source": None}


def _fetch_sector_history(code: Optional[str], category: Optional[str]) -> Optional[pd.DataFrame]:
    if not code:
        return None
    try:
        if category == "concept":
            return ak.stock_board_concept_hist_em(symbol=code)
        return ak.stock_board_industry_hist_em(symbol=code)
    except Exception:
        return None


@retry_with_backoff(retries=3, backoff_in_seconds=2)
def _fetch_sector_history_retry(code: str, category: Optional[str]) -> Optional[pd.DataFrame]:
    if category == "concept":
        return ak.stock_board_concept_hist_em(symbol=code)
    return ak.stock_board_industry_hist_em(symbol=code)


def _normalize_sector_hist_df(df: Optional[pd.DataFrame]) -> Optional[pd.DataFrame]:
    if df is None or df.empty:
        return None

    df = df.copy()
    date_col = _first_existing_column(df, ["日期", "date", "Date"]) or df.columns[0]
    open_col = _first_existing_column(df, ["开盘", "open", "Open"])
    close_col = _first_existing_column(df, ["收盘", "close", "Close"])
    high_col = _first_existing_column(df, ["最高", "high", "High"])
    low_col = _first_existing_column(df, ["最低", "low", "Low"])
    vol_col = _first_existing_column(df, ["成交量", "volume", "Volume"])

    out = pd.DataFrame()
    out["Date"] = df[date_col].astype(str)
    if open_col:
        out["Open"] = pd.to_numeric(df[open_col], errors="coerce")
    if high_col:
        out["High"] = pd.to_numeric(df[high_col], errors="coerce")
    if low_col:
        out["Low"] = pd.to_numeric(df[low_col], errors="coerce")
    if close_col:
        out["Close"] = pd.to_numeric(df[close_col], errors="coerce")
    if vol_col:
        out["Volume"] = pd.to_numeric(df[vol_col], errors="coerce")

    # Sort ascending by Date so rolling indicators work as expected
    out = out.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
    out = out.fillna(0)
    return out


def get_sector_history(
    sector_name: str,
    category: Optional[str] = None,
    days: int = 60,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch sector (industry/concept) daily history and compute technical indicators.

    Returns a structure similar to get_price_history() but keyed for sectors.
    """
    catalog = _load_sector_catalog()
    match = _match_sector(sector_name, category, catalog)

    history_df = None
    if match.get("code"):
        try:
            history_df = _fetch_sector_history_retry(match.get("code"), match.get("category"))
        except Exception:
            history_df = None

    history_df = _normalize_sector_hist_df(history_df)

    if history_df is not None and not history_df.empty:
        if end_date:
            history_df = history_df[history_df["Date"] <= end_date]
        history_df = history_df.tail(max(1, int(days))).reset_index(drop=True)
        history_df = calculate_technical_indicators(history_df)

    records = _df_to_records(history_df)
    snippet = history_df.tail(5).to_string() if history_df is not None and not history_df.empty else ""
    latest_close = history_df.iloc[-1]["Close"] if history_df is not None and not history_df.empty else None

    return {
        "sector": match,
        "end_date": end_date or datetime.now().strftime("%Y-%m-%d"),
        "latest_close": float(latest_close) if latest_close is not None else None,
        "records": records,
        "recent_prices_text": snippet,
    }


@retry_with_backoff(retries=3, backoff_in_seconds=2)
def _fetch_sector_constituents_raw(sector_display_name: str, category: Optional[str]) -> Optional[pd.DataFrame]:
    # akshare constituents APIs use board name (not code) for Eastmoney endpoints.
    if category == "concept":
        return ak.stock_board_concept_cons_em(symbol=sector_display_name)
    return ak.stock_board_industry_cons_em(symbol=sector_display_name)


def get_sector_constituents(
    sector_name: str,
    category: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """Fetch sector constituents (stocks in the board)."""
    catalog = _load_sector_catalog()
    match = _match_sector(sector_name, category, catalog)

    df = None
    try:
        df = _fetch_sector_constituents_raw(match.get("name") or sector_name, match.get("category"))
    except Exception:
        df = None

    if df is None or df.empty:
        return {"sector": match, "items": []}

    code_col = _first_existing_column(df, ["代码", "股票代码", "symbol", "Symbol"]) or df.columns[0]
    name_col = _first_existing_column(df, ["名称", "股票名称", "name", "Name"])
    price_col = _first_existing_column(df, ["最新价", "最新", "现价", "price", "Price"])
    pct_col = _first_existing_column(df, ["涨跌幅", "涨跌", "pct", "change_pct", "Change%"])

    items: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        symbol = str(row.get(code_col, "")).strip()
        if not symbol:
            continue
        raw_pct = row.get(pct_col) if pct_col else None
        pct_val = None
        if raw_pct is not None:
            try:
                pct_val = float(str(raw_pct).replace("%", ""))
            except Exception:
                pct_val = None

        price_val = None
        if price_col:
            try:
                price_val = float(row.get(price_col))
            except Exception:
                price_val = None

        items.append(
            {
                "symbol": symbol,
                "name": str(row.get(name_col, "")).strip() if name_col else "",
                "latest_price": price_val,
                "change_pct": pct_val,
            }
        )
        if len(items) >= int(limit):
            break

    return {"sector": match, "items": items}


@retry_with_backoff(retries=3, backoff_in_seconds=2)
def _fetch_sector_spot_df(category: Optional[str]) -> Optional[pd.DataFrame]:
    if category == "concept":
        return ak.stock_board_concept_name_em()
    return ak.stock_board_industry_name_em()


def get_sector_rankings(
    category: str = "industry",
    top_n: int = 20,
) -> Dict[str, Any]:
    """Get latest sector leaderboard based on real-time/spot board data.

    category: 'industry' or 'concept'
    """
    cat = "concept" if str(category).lower().startswith("con") else "industry"
    df = None
    try:
        df = _fetch_sector_spot_df(cat)
    except Exception:
        df = None

    if df is None or df.empty:
        return {"category": cat, "gainers": [], "losers": []}

    name_col = _first_existing_column(df, ["板块名称", "概念名称", "行业名称", "名称", "板块"]) or df.columns[0]
    code_col = _first_existing_column(df, ["板块代码", "代码", "板块ID", "id"])
    pct_col = _first_existing_column(df, ["涨跌幅", "涨跌幅(%)", "pct", "change_pct"])

    tmp = df.copy()
    tmp["__name"] = tmp[name_col].astype(str).str.strip()
    tmp["__code"] = tmp[code_col].astype(str).str.strip() if code_col else None
    if pct_col:
        tmp["__pct"] = pd.to_numeric(tmp[pct_col].astype(str).str.replace("%", ""), errors="coerce")
    else:
        tmp["__pct"] = pd.NA

    tmp = tmp.dropna(subset=["__name"])
    gainers_df = tmp.sort_values("__pct", ascending=False).head(int(top_n))
    losers_df = tmp.sort_values("__pct", ascending=True).head(int(top_n))

    def to_items(part: pd.DataFrame) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for _, row in part.iterrows():
            items.append(
                {
                    "name": row.get("__name"),
                    "code": row.get("__code") if code_col else None,
                    "category": cat,
                    "change_pct": float(row.get("__pct")) if pd.notna(row.get("__pct")) else None,
                    "source": "akshare",
                }
            )
        return items

    return {"category": cat, "gainers": to_items(gainers_df), "losers": to_items(losers_df)}


def build_sector_analysis_payload(
    sector_name: str,
    category: Optional[str] = None,
    target_date: Optional[str] = None,
    history_days: int = 60,
    news_days_lookback: int = 3,
    constituents_limit: int = 50,
    include_constituents: bool = True,
) -> Dict[str, Any]:
    """Bundle sector info + history + news (+ constituents)."""
    info = get_sector_info(sector_name, category=category)
    history = get_sector_history(sector_name, category=category, days=history_days, end_date=target_date)
    news = get_sector_news(sector_name, category=category, target_date=target_date, days_lookback=news_days_lookback)
    constituents = (
        get_sector_constituents(sector_name, category=category, limit=constituents_limit)
        if include_constituents
        else {"sector": info.get("sector"), "items": []}
    )
    return {
        "sector": info.get("sector"),
        "ref_date": target_date or datetime.now().strftime("%Y-%m-%d"),
        "info": info,
        "history": history,
        "news": news,
        "constituents": constituents,
    }


def get_sector_info(sector_name: str, category: Optional[str] = None) -> Dict[str, Any]:
    catalog = _load_sector_catalog()
    match = _match_sector(sector_name, category, catalog)

    history_df = _fetch_sector_history(match.get("code"), match.get("category"))
    latest = None
    change_pct = None
    change_5d = None
    latest_date = None

    if history_df is not None and not history_df.empty:
        date_col = _first_existing_column(history_df, ["日期", "date", "Date"]) or history_df.columns[0]
        close_col = _first_existing_column(history_df, ["收盘", "close", "Close"])
        pct_col = _first_existing_column(history_df, ["涨跌幅", "pct_change", "pct", "change_pct"])

        history_df = history_df.copy()
        latest_row = history_df.iloc[-1]
        latest_date = str(latest_row.get(date_col, ""))

        if close_col and close_col in history_df.columns:
            try:
                latest = float(latest_row.get(close_col))
            except Exception:
                latest = None

            if len(history_df) >= 6:
                try:
                    prior_close = float(history_df.iloc[-6].get(close_col))
                    if prior_close:
                        change_5d = (latest / prior_close - 1) * 100
                except Exception:
                    change_5d = None

        if pct_col and pct_col in history_df.columns:
            try:
                change_pct = float(str(latest_row.get(pct_col)).replace("%", ""))
            except Exception:
                change_pct = None

    if change_pct is not None:
        if change_pct > 1:
            trend_label = "up"
        elif change_pct < -1:
            trend_label = "down"
        else:
            trend_label = "flat"
    else:
        trend_label = "unknown"

    return {
        "sector": match,
        "latest_date": latest_date,
        "latest_close": latest,
        "change_pct": change_pct,
        "change_5d": change_5d,
        "trend_label": trend_label,
    }


def get_sector_news(
    sector_name: str,
    category: Optional[str] = None,
    target_date: Optional[str] = None,
    days_lookback: int = 3,
    max_items: int = 20,
) -> List[Dict[str, Any]]:
    catalog = _load_sector_catalog()
    match = _match_sector(sector_name, category, catalog)

    end_dt = datetime.now()
    if target_date:
        try:
            end_dt = datetime.strptime(target_date, "%Y-%m-%d")
            end_dt = end_dt.replace(hour=23, minute=59, second=59)
        except ValueError:
            pass
    start_dt = (end_dt - timedelta(days=days_lookback)).replace(hour=0, minute=0, second=0)

    def is_in_range(pub_time_str: str) -> bool:
        if not pub_time_str:
            return False
        try:
            clean_str = pub_time_str.strip()
            if len(clean_str) == 10:
                pub_dt = datetime.strptime(clean_str, "%Y-%m-%d")
            elif len(clean_str) >= 19:
                pub_dt = datetime.strptime(clean_str[:19], "%Y-%m-%d %H:%M:%S")
            else:
                pub_dt = datetime.strptime(clean_str, "%Y-%m-%d")
            return start_dt <= pub_dt <= end_dt
        except Exception:
            return False

    df = None
    try:
        if match.get("category") == "concept":
            df = ak.stock_board_concept_news_em(symbol=match.get("name"))
        else:
            df = ak.stock_board_industry_news_em(symbol=match.get("name"))
    except Exception:
        df = None

    if df is None or df.empty:
        return []

    title_col = _first_existing_column(df, ["新闻标题", "标题", "title"]) or df.columns[0]
    summary_col = _first_existing_column(df, ["新闻内容", "摘要", "内容", "summary"])
    time_col = _first_existing_column(df, ["发布时间", "时间", "publish_time", "date"]) or df.columns[0]
    url_col = _first_existing_column(df, ["新闻链接", "链接", "url"])

    items: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        publish_time = str(row.get(time_col, "")).strip()
        if not is_in_range(publish_time):
            continue
        items.append({
            "title": str(row.get(title_col, "")).strip(),
            "summary": str(row.get(summary_col, "")).strip() if summary_col else "",
            "publish_time": publish_time,
            "url": str(row.get(url_col, "")).strip() if url_col else "",
            "source": "akshare",
        })
        if len(items) >= max_items:
            break
    return items

def get_price_history(symbol: str, market: str, days: int = 30, end_date: Optional[str] = None) -> Dict[str, Any]:
    """Fetch price history (with caching) and add technical indicators."""
    
    # 1. Fetch raw data (now handles caching internally)
    df = get_price_history_cached(symbol, market, days=days, end_date=end_date)
    
    # 2. Add indicators
    if df is not None and not df.empty:
        df = calculate_technical_indicators(df)
    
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
    """Fetch news (wrapper for fetcher.get_symbol_news to match interface)."""
    # Note: Full content fetching logic was in original tools.py, moving it here or into fetcher?
    # Keeping it simple for now, assuming fetcher.get_symbol_news does basic fetching.
    # If fetch_full_content is needed, we should add logic here or update fetcher.
    
    items = get_symbol_news(symbol, market, target_date=target_date, days_lookback=days_lookback)
    
    # TODO: Implement full text fetching if strictly required, but for now 
    # relying on summaries is often safer/faster. 
    # If implemented, it should also use ThreadPool if many URLs.
    
    return items

def build_analysis_payload(symbol: str, market: str, target_date: Optional[str] = None, days: int = 30, days_lookback: int = 3, fetch_full_content: bool = False) -> Dict[str, Any]:
    """Bundle price data and news."""
    price = get_price_history(symbol, market, days=days, end_date=target_date)
    news = get_news(symbol, market, target_date=target_date, days_lookback=days_lookback, fetch_full_content=fetch_full_content)
    return {
        "symbol": symbol,
        "market": market,
        "ref_date": target_date or datetime.now().strftime("%Y-%m-%d"),
        "price": price,
        "news": news,
    }

def fetch_batch_analysis(
    targets: List[tuple],
    days: int = 30,
    days_lookback: int = 3,
    max_workers: int = 2,
    per_task_timeout: int = 25,
) -> List[Dict[str, Any]]:
    """
    Fetch analysis payloads concurrently.
    targets: List of (symbol, market) tuples.
    """
    results = []
    with ThreadPoolExecutor(max_workers=max(1, int(max_workers))) as executor:
        future_to_target = {
            executor.submit(build_analysis_payload, sym, mkt, days=days, days_lookback=days_lookback): (sym, mkt)
            for sym, mkt in targets
        }
        
        for future in as_completed(future_to_target):
            sym, mkt = future_to_target[future]
            try:
                data = future.result(timeout=per_task_timeout)
                results.append(data)
            except TimeoutError:
                print(f"Timeout while fetching bundle for {sym}")
                results.append({
                    "symbol": sym,
                    "market": mkt,
                    "error": f"timeout after {per_task_timeout}s",
                })
            except Exception as e:
                # Log error and append a partial/empty result or skip
                print(f"Failed to fetch bundle for {sym}: {e}")
                results.append({
                    "symbol": sym,
                    "market": mkt,
                    "error": str(e)
                })
                
    return results
