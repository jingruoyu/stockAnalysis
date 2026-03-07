from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple
import difflib
import re
import math
import logging
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError
import akshare as ak

from src.market.fetcher import get_price_history_cached, get_symbol_news
from src.market.finnhub_client import fetch_market_news as finnhub_market_news, is_enabled as finnhub_enabled
from src.market.indicators import calculate_technical_indicators
from src.utils.retry import retry_with_backoff

logger = logging.getLogger(__name__)

_SECTOR_CATALOG_CACHE = {"ts": None, "items": []}
_SECTOR_CATALOG_TTL_SECONDS = 3600


def _safe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(str(value).replace("%", "").replace(",", "").strip())
    except Exception:
        return None


def _normalize_us_symbol(symbol: str) -> str:
    raw = str(symbol or "").strip().upper()
    if not raw:
        return ""
    # Eastmoney US quote code can be like "105.AAPL".
    if "." in raw and raw.split(".", 1)[0].isdigit():
        raw = raw.split(".", 1)[1]
    return raw


def _normalize_hk_symbol(symbol: str) -> str:
    raw = str(symbol or "").strip().upper()
    if not raw:
        return ""
    if raw.endswith(".HK"):
        return raw
    if "." in raw:
        raw = raw.split(".", 1)[-1]
    digits = "".join(ch for ch in raw if ch.isdigit())
    if digits:
        # yfinance supports 4-digit HK codes, e.g. 0700.HK
        return f"{digits.zfill(4)}.HK"
    return raw


def _dedupe_targets(targets: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    seen = set()
    out: List[Tuple[str, str]] = []
    for symbol, market in targets:
        key = (str(symbol).upper(), str(market).upper())
        if not symbol or key in seen:
            continue
        seen.add(key)
        out.append((symbol, market))
    return out


@retry_with_backoff(retries=3, backoff_in_seconds=2)
def _fetch_a_spot_df() -> pd.DataFrame:
    return ak.stock_zh_a_spot_em()


@retry_with_backoff(retries=3, backoff_in_seconds=2)
def _fetch_us_spot_df() -> pd.DataFrame:
    return ak.stock_us_spot_em()


@retry_with_backoff(retries=3, backoff_in_seconds=2)
def _fetch_hk_spot_df() -> pd.DataFrame:
    return ak.stock_hk_spot_em()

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


def discover_market_symbols(
    include_a_share: bool = True,
    include_us: bool = True,
    include_hk: bool = True,
    max_symbols_per_market: int = 80,
) -> Dict[str, Any]:
    """Discover high-activity symbols across markets.

    The output is intended to expand beyond config.json static lists.
    """
    limit = max(1, int(max_symbols_per_market))
    discovered: List[Tuple[str, str]] = []
    by_market: Dict[str, List[Dict[str, Any]]] = {"A": [], "US/HK": []}

    if include_a_share:
        try:
            df = _fetch_a_spot_df()
            code_col = _first_existing_column(df, ["代码", "symbol", "Symbol"]) or df.columns[0]
            name_col = _first_existing_column(df, ["名称", "name", "Name"])
            turn_col = _first_existing_column(df, ["成交额", "amount", "turnover"])
            pct_col = _first_existing_column(df, ["涨跌幅", "pct", "change_pct"])
            amp_col = _first_existing_column(df, ["振幅", "amplitude"])

            tmp = df.copy()
            tmp["__symbol"] = tmp[code_col].astype(str).str.strip()
            tmp["__name"] = tmp[name_col].astype(str).str.strip() if name_col else ""
            tmp["__turn"] = pd.to_numeric(tmp[turn_col], errors="coerce") if turn_col else 0
            tmp["__pct"] = pd.to_numeric(tmp[pct_col].astype(str).str.replace("%", ""), errors="coerce") if pct_col else 0
            tmp["__amp"] = pd.to_numeric(tmp[amp_col].astype(str).str.replace("%", ""), errors="coerce") if amp_col else 0

            # Prefer liquid and moving names, and avoid ST risk labels.
            tmp = tmp[~tmp["__name"].str.contains("ST", case=False, na=False)]
            tmp["__score"] = tmp["__turn"].fillna(0) / 1e8 + tmp["__pct"].abs().fillna(0) + tmp["__amp"].fillna(0) * 0.6
            tmp = tmp.sort_values(["__score", "__turn"], ascending=False).head(limit)

            for _, row in tmp.iterrows():
                symbol = str(row.get("__symbol", "")).strip()
                if not symbol:
                    continue
                discovered.append((symbol, "A"))
                by_market["A"].append(
                    {
                        "symbol": symbol,
                        "market": "A",
                        "name": str(row.get("__name", "")).strip(),
                        "change_pct": _safe_float(row.get("__pct")),
                        "turnover": _safe_float(row.get("__turn")),
                    }
                )
        except Exception as exc:
            logger.warning("Failed to discover A-share symbols: %s", exc)

    if include_us:
        try:
            df = _fetch_us_spot_df()
            code_col = _first_existing_column(df, ["代码", "symbol", "Symbol"]) or df.columns[0]
            name_col = _first_existing_column(df, ["名称", "name", "Name"])
            vol_col = _first_existing_column(df, ["成交量", "volume", "Volume"])
            pct_col = _first_existing_column(df, ["涨跌幅", "pct", "change_pct"])

            tmp = df.copy()
            tmp["__symbol"] = tmp[code_col].astype(str).apply(_normalize_us_symbol)
            tmp["__name"] = tmp[name_col].astype(str).str.strip() if name_col else ""
            tmp["__vol"] = pd.to_numeric(tmp[vol_col], errors="coerce") if vol_col else 0
            tmp["__pct"] = pd.to_numeric(tmp[pct_col].astype(str).str.replace("%", ""), errors="coerce") if pct_col else 0
            tmp["__score"] = tmp["__vol"].fillna(0) / 1e6 + tmp["__pct"].abs().fillna(0)
            tmp = tmp.sort_values(["__score", "__vol"], ascending=False).head(limit)

            for _, row in tmp.iterrows():
                symbol = str(row.get("__symbol", "")).strip()
                if not symbol:
                    continue
                discovered.append((symbol, "US/HK"))
                by_market["US/HK"].append(
                    {
                        "symbol": symbol,
                        "market": "US/HK",
                        "name": str(row.get("__name", "")).strip(),
                        "change_pct": _safe_float(row.get("__pct")),
                        "volume": _safe_float(row.get("__vol")),
                    }
                )
        except Exception as exc:
            logger.warning("Failed to discover US symbols: %s", exc)

    if include_hk:
        try:
            df = _fetch_hk_spot_df()
            code_col = _first_existing_column(df, ["代码", "symbol", "Symbol"]) or df.columns[0]
            name_col = _first_existing_column(df, ["名称", "name", "Name"])
            vol_col = _first_existing_column(df, ["成交量", "volume", "Volume"])
            pct_col = _first_existing_column(df, ["涨跌幅", "pct", "change_pct"])

            tmp = df.copy()
            tmp["__symbol"] = tmp[code_col].astype(str).apply(_normalize_hk_symbol)
            tmp["__name"] = tmp[name_col].astype(str).str.strip() if name_col else ""
            tmp["__vol"] = pd.to_numeric(tmp[vol_col], errors="coerce") if vol_col else 0
            tmp["__pct"] = pd.to_numeric(tmp[pct_col].astype(str).str.replace("%", ""), errors="coerce") if pct_col else 0
            tmp["__score"] = tmp["__vol"].fillna(0) / 1e6 + tmp["__pct"].abs().fillna(0)
            tmp = tmp.sort_values(["__score", "__vol"], ascending=False).head(limit)

            for _, row in tmp.iterrows():
                symbol = str(row.get("__symbol", "")).strip()
                if not symbol:
                    continue
                discovered.append((symbol, "US/HK"))
                by_market["US/HK"].append(
                    {
                        "symbol": symbol,
                        "market": "US/HK",
                        "name": str(row.get("__name", "")).strip(),
                        "change_pct": _safe_float(row.get("__pct")),
                        "volume": _safe_float(row.get("__vol")),
                    }
                )
        except Exception as exc:
            logger.warning("Failed to discover HK symbols: %s", exc)

    deduped = _dedupe_targets(discovered)
    return {
        "targets": deduped,
        "by_market": by_market,
        "total": len(deduped),
    }


def fetch_broad_market_news(
    target_date: Optional[str] = None,
    days_lookback: int = 3,
    categories: Optional[List[str]] = None,
    max_items_per_category: int = 40,
) -> Dict[str, Any]:
    """Fetch broad market news across categories when Finnhub is enabled."""
    cats = categories or ["general", "forex", "crypto", "merger"]
    end_dt = datetime.now()
    if target_date:
        try:
            end_dt = datetime.strptime(target_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
        except Exception:
            pass
    start_dt = (end_dt - timedelta(days=max(1, int(days_lookback)))).replace(hour=0, minute=0, second=0)

    def _in_range(ts: str) -> bool:
        if not ts:
            return False
        try:
            clean = ts.strip()
            if len(clean) >= 19:
                dt = datetime.strptime(clean[:19], "%Y-%m-%d %H:%M:%S")
            else:
                dt = datetime.strptime(clean[:10], "%Y-%m-%d")
            return start_dt <= dt <= end_dt
        except Exception:
            return False

    by_category: Dict[str, List[Dict[str, Any]]] = {}
    merged: List[Dict[str, Any]] = []

    if not finnhub_enabled():
        return {"enabled": False, "news": [], "by_category": {}, "total": 0}

    cap = max(1, int(max_items_per_category))
    for cat in cats:
        try:
            raw = finnhub_market_news(category=cat) or []
            filtered = [x for x in raw if _in_range(x.get("publish_time", ""))][:cap]
            by_category[cat] = filtered
            merged.extend(filtered)
        except Exception as exc:
            logger.warning("Failed to fetch market news category=%s: %s", cat, exc)
            by_category[cat] = []

    dedup = []
    seen = set()
    for item in merged:
        key = (item.get("title", "").strip(), item.get("publish_time", "").strip())
        if key in seen or not key[0]:
            continue
        seen.add(key)
        dedup.append(item)

    dedup.sort(key=lambda x: x.get("publish_time", ""), reverse=True)
    return {"enabled": True, "news": dedup, "by_category": by_category, "total": len(dedup)}


def detect_sector_opportunities(
    categories: Optional[List[str]] = None,
    top_n: int = 20,
    history_days: int = 60,
    volatility_days: int = 20,
    bullish_threshold: float = 2.0,
    volatility_threshold: float = 3.2,
) -> Dict[str, Any]:
    """Scan sectors and return potentially bullish or high-volatility opportunities."""
    cats = categories or ["industry", "concept"]
    candidates: Dict[str, Dict[str, Any]] = {}

    for cat in cats:
        rank = get_sector_rankings(category=cat, top_n=top_n)
        pool = (rank.get("gainers") or []) + (rank.get("losers") or [])
        for item in pool:
            name = item.get("name")
            if not name:
                continue
            key = f"{cat}:{name}"
            candidates[key] = {
                "name": name,
                "code": item.get("code"),
                "category": cat,
                "daily_change_pct": _safe_float(item.get("change_pct")),
            }

    records: List[Dict[str, Any]] = []
    for _, meta in candidates.items():
        history = get_sector_history(
            sector_name=meta["name"],
            category=meta.get("category"),
            days=max(history_days, volatility_days + 5),
        )
        rows = history.get("records") or []
        if not rows:
            continue

        closes = pd.Series([_safe_float(x.get("Close")) for x in rows]).dropna()
        vol_20d = None
        if len(closes) >= max(5, int(volatility_days)):
            ret = closes.pct_change().dropna().tail(int(volatility_days))
            if not ret.empty:
                vol_20d = float(ret.std() * math.sqrt(max(1, int(volatility_days))) * 100)

        info = get_sector_info(meta["name"], category=meta.get("category"))
        chg_5d = _safe_float(info.get("change_5d"))
        chg_1d = _safe_float(meta.get("daily_change_pct"))
        bullish_score = (0.6 * (chg_1d or 0.0)) + (0.4 * (chg_5d or 0.0))
        volatility_score = (vol_20d or 0.0) + 0.35 * abs(chg_1d or 0.0)

        tag = []
        if bullish_score >= bullish_threshold:
            tag.append("bullish")
        if volatility_score >= volatility_threshold:
            tag.append("volatile")
        if not tag:
            continue

        records.append(
            {
                "sector": info.get("sector") or {"name": meta.get("name"), "category": meta.get("category")},
                "daily_change_pct": chg_1d,
                "change_5d": chg_5d,
                "volatility_pct": vol_20d,
                "bullish_score": bullish_score,
                "volatility_score": volatility_score,
                "signals": tag,
            }
        )

    bullish = sorted(
        [x for x in records if "bullish" in (x.get("signals") or [])],
        key=lambda x: x.get("bullish_score") or 0,
        reverse=True,
    )
    volatile = sorted(
        [x for x in records if "volatile" in (x.get("signals") or [])],
        key=lambda x: x.get("volatility_score") or 0,
        reverse=True,
    )

    return {
        "scan_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bullish": bullish,
        "volatile": volatile,
        "all_candidates": records,
        "count": len(records),
    }


def fetch_market_wide_analysis(
    manual_targets: Optional[List[Tuple[str, str]]] = None,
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
    """Build a large analysis package: dynamic symbols + news + sector opportunities."""
    base_targets = manual_targets or []
    discovery = discover_market_symbols(
        include_a_share=include_a_share,
        include_us=include_us,
        include_hk=include_hk,
        max_symbols_per_market=max_symbols_per_market,
    )

    all_targets = _dedupe_targets((base_targets or []) + (discovery.get("targets") or []))
    bundles = fetch_batch_analysis(
        targets=all_targets,
        days=days,
        days_lookback=news_days_lookback,
        max_workers=max_workers,
        per_task_timeout=35,
    )
    sector_signals = detect_sector_opportunities(top_n=sector_top_n) if include_sector_scan else {
        "scan_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bullish": [],
        "volatile": [],
        "all_candidates": [],
        "count": 0,
    }
    broad_news = fetch_broad_market_news(days_lookback=news_days_lookback) if include_market_news else {
        "enabled": False,
        "news": [],
        "by_category": {},
        "total": 0,
    }

    return {
        "ref_date": datetime.now().strftime("%Y-%m-%d"),
        "targets": all_targets,
        "symbol_count": len(all_targets),
        "symbol_bundles": bundles,
        "discovery": discovery,
        "sector_opportunities": sector_signals,
        "market_news": broad_news,
    }
