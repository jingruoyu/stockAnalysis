import akshare as ak
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
import logging

from src.utils.retry import retry_with_backoff
from src.database.core import open_db, init_db, upsert_symbol, get_symbol_id, get_latest_price_date, get_price_history_df, insert_price_daily
from src.market.finnhub_client import fetch_company_news as finnhub_company_news, is_enabled as finnhub_enabled

logger = logging.getLogger(__name__)

DB_PATH = "data/stock_analysis.db"

def _df_to_records(df: Optional[pd.DataFrame]) -> List[Dict[str, Any]]:
    if df is None or df.empty:
        return []
    # Ensure Date column is string format if it exists
    if 'Date' in df.columns and not pd.api.types.is_string_dtype(df['Date']):
         df = df.copy()
         df['Date'] = df['Date'].astype(str)
    return df.to_dict(orient="records")

@retry_with_backoff(retries=3, backoff_in_seconds=2)
def fetch_a_share_raw(symbol: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
    try:
        df = ak.stock_zh_a_hist(symbol=symbol, period="daily", start_date=start_date, end_date=end_date)
        if df.empty:
            return None
        return df.rename(columns={
            "日期": "Date",
            "开盘": "Open",
            "收盘": "Close",
            "最高": "High",
            "最低": "Low",
            "成交量": "Volume"
        })
    except KeyError:
        # Akshare sometimes raises KeyError for non-trading days or invalid symbols
        return None

@retry_with_backoff(retries=3, backoff_in_seconds=2)
def fetch_us_hk_raw(symbol: str, start_date_obj: datetime, end_date_obj: datetime) -> Optional[pd.DataFrame]:
    ticker = yf.Ticker(symbol)
    hist = ticker.history(
        start=start_date_obj.strftime("%Y-%m-%d"),
        end=(end_date_obj + timedelta(days=1)).strftime("%Y-%m-%d")
    )
    if hist.empty:
        return None
    hist = hist.reset_index()
    hist['Date'] = hist['Date'].dt.strftime('%Y-%m-%d')
    return hist

def get_price_history_cached(symbol: str, market: str, days: int = 30, end_date: Optional[str] = None) -> Optional[pd.DataFrame]:
    """
    Fetch price history with caching strategy:
    1. Check DB for latest data.
    2. If stale, fetch only missing part from API.
    3. Update DB.
    4. Return full requested history from DB.
    """
    conn = open_db(DB_PATH)
    try:
        init_db(conn) # Ensure tables exist
        
        # 1. Resolve target date range
        target_end_dt = datetime.strptime(end_date, "%Y-%m-%d") if end_date else datetime.now()
        target_end_str = target_end_dt.strftime("%Y-%m-%d")
        
        # 2. Check Cache Status
        symbol_id = get_symbol_id(conn, symbol, market)
        latest_db_date = None
        
        if symbol_id:
            latest_db_date = get_latest_price_date(conn, symbol_id)
        
        # Determine if we need to fetch
        need_fetch = False
        fetch_start_dt = None
        
        if not symbol_id:
            # New symbol
            need_fetch = True
            fetch_start_dt = target_end_dt - timedelta(days=days + 30) # Buffer
            # Create symbol entry now
            symbol_id = upsert_symbol(conn, symbol, market)
            conn.commit()
        elif not latest_db_date:
            # Symbol exists but no data
            need_fetch = True
            fetch_start_dt = target_end_dt - timedelta(days=days + 30)
        else:
            last_dt = datetime.strptime(latest_db_date, "%Y-%m-%d")
            # If DB is behind target date (and it's not a weekend/holiday check, simplistic check: if gap > 0 days)
            # Actually, to be safe, if last_dt < target_end_dt (ignoring time), try fetch
            if last_dt.date() < target_end_dt.date():
                need_fetch = True
                fetch_start_dt = last_dt + timedelta(days=1)

        if need_fetch and fetch_start_dt <= target_end_dt:
            logger.info(f"Cache miss for {symbol}: fetching from {fetch_start_dt.date()} to {target_end_dt.date()}")
            new_df = None
            try:
                if market == "A":
                    s_str = fetch_start_dt.strftime("%Y%m%d")
                    e_str = target_end_dt.strftime("%Y%m%d")
                    new_df = fetch_a_share_raw(symbol, s_str, e_str)
                else:
                    new_df = fetch_us_hk_raw(symbol, fetch_start_dt, target_end_dt)
                
                if new_df is not None and not new_df.empty:
                     records = _df_to_records(new_df)
                     conn.execute("BEGIN IMMEDIATE;")
                     insert_price_daily(conn, symbol_id, records)
                     conn.execute("COMMIT;")
            except Exception as e:
                logger.error(f"Failed to update cache for {symbol}: {e}")
                # Fallback: continue to return what we have in DB
        
        # 4. Return from DB
        return get_price_history_df(conn, symbol_id, days)
        
    finally:
        conn.close()

def get_symbol_news(symbol: str, market: str = "US", target_date: Optional[str] = None, days_lookback: int = 3) -> List[Dict[str, Any]]:
    """
    Fetch news for a symbol with specific date filtering.
    Crucial for backtesting: ensures we only see news available at 'target_date'.
    
    Note: Public APIs (yfinance/akshare) usually only return RECENT news. 
    Fetching news for a target_date far in the past may return empty results due to source limitations.
    """
    news_list = []

    # Prepare date boundaries
    end_dt = datetime.now()
    if target_date:
        try:
            end_dt = datetime.strptime(target_date, "%Y-%m-%d")
            # Set time to end of day 23:59:59 to include all news of that day
            end_dt = end_dt.replace(hour=23, minute=59, second=59)
        except ValueError:
            logger.warning(f"Invalid target_date format: {target_date}, utilizing current time.")
    
    start_dt = end_dt - timedelta(days=days_lookback)
    # Reset start time to 00:00:00
    start_dt = start_dt.replace(hour=0, minute=0, second=0)

    def is_in_range(pub_time_str: str) -> bool:
        if not pub_time_str:
            return False
        try:
            # Handle various formats: "YYYY-MM-DD", "YYYY-MM-DD HH:MM:SS", etc.
            # Truncate or pad to handle common patterns
            clean_str = pub_time_str.strip()
            if len(clean_str) == 10: # YYYY-MM-DD
                 pub_dt = datetime.strptime(clean_str, "%Y-%m-%d")
            elif len(clean_str) >= 19: # YYYY-MM-DD HH:MM:SS...
                 pub_dt = datetime.strptime(clean_str[:19], "%Y-%m-%d %H:%M:%S")
            else:
                 # Fallback attempt
                 pub_dt = datetime.strptime(clean_str, "%Y-%m-%d")
            
            # Strict filtering: start_dt <= pub <= end_dt
            # For backtesting, strictly NO FUTURE NEWS relative to target_date
            return start_dt <= pub_dt <= end_dt
        except Exception:
            return False # Conservative: if can't parse, exclude it
    
    if market == "A":
        try:
            # No retry here yet as akshare news is not wrapped in retry_with_backoff above
            # implementing inline retry or separate function recommended for production
            df = ak.stock_news_em(symbol=symbol)
            if not df.empty:
                for _, row in df.head(50).iterrows():
                    pub_time = row.get("发布时间", "")
                    if is_in_range(pub_time):
                        news_list.append({
                            "title": row.get("新闻标题", ""),
                            "summary": (row.get("新闻内容") or "")[:200],
                            "publish_time": pub_time,
                            "url": row.get("新闻链接", ""),
                            "source": "akshare"
                        })
                        if len(news_list) >= 50:
                            break
        except Exception as e:
            logger.error(f"Error fetching A-share news for {symbol}: {e}")

    else:
        try:
            # 1) Finnhub company news supports historical ranges; use it when available.
            if finnhub_enabled():
                fin_items = finnhub_company_news(symbol=symbol, start_date=start_dt, end_date=end_dt)
                for it in fin_items:
                    pub_time_str = it.get("publish_time", "")
                    if is_in_range(pub_time_str):
                        news_list.append({
                            "title": it.get("title", ""),
                            "summary": it.get("summary", ""),
                            "publish_time": pub_time_str,
                            "url": it.get("url", ""),
                            "source": "finnhub",
                        })

            # 2) yfinance as a secondary source (often only recent items)
            ticker = yf.Ticker(symbol)
            # yf.Ticker.news property access usually triggers network
            news = ticker.news or []
            for item in news:
                content = item.get('content', {})
                if not content:
                    continue
                    
                pub_date_str = content.get('pubDate', '')
                if pub_date_str:
                    try:
                        pub_dt = datetime.fromisoformat(pub_date_str.replace('Z', '+00:00'))
                        pub_time_str = pub_dt.strftime('%Y-%m-%d %H:%M:%S')
                    except:
                        pub_time_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                else:
                    pub_time_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                
                if is_in_range(pub_time_str):
                    url = ""
                    click_through = content.get('clickThroughUrl')
                    canonical = content.get('canonicalUrl')
                    
                    if click_through:
                        url = click_through.get('url', '')
                    elif canonical:
                        url = canonical.get('url', '')
                    
                    news_list.append({
                        "title": content.get('title', ''),
                        "summary": content.get('summary', ''),
                        "publish_time": pub_time_str,
                        "url": url,
                        "source": "yfinance"
                    })
                    if len(news_list) >= 50:
                        break
        except Exception as e:
             logger.error(f"Error fetching US/HK news for {symbol}: {e}")

    # Deduplication logic
    unique_news = []
    seen_titles = set()
    
    for item in news_list:
        title = item.get("title", "").strip()
        if not title:
            continue
            
        # Check for exact duplicate title
        if title in seen_titles:
            continue
            
        seen_titles.add(title)
        unique_news.append(item)
        
        if len(unique_news) >= 20:
            break

    return unique_news
