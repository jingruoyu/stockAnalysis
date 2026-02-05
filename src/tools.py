from datetime import datetime
from typing import Optional, List, Dict, Any
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed

from src.market.fetcher import get_price_history_cached, get_symbol_news
from src.market.indicators import calculate_technical_indicators
from src.utils.retry import retry_with_backoff

# Re-exporting _df_to_records to maintain compatibility if needed, though simpler to redefine or import
def _df_to_records(df: Optional[pd.DataFrame]) -> List[Dict[str, Any]]:
    if df is None or df.empty:
        return []
    if 'Date' in df.columns and not pd.api.types.is_string_dtype(df['Date']):
         df = df.copy()
         df['Date'] = df['Date'].astype(str)
    return df.to_dict(orient="records")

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

def fetch_batch_analysis(targets: List[tuple], days: int = 30, days_lookback: int = 3) -> List[Dict[str, Any]]:
    """
    Fetch analysis payloads concurrently.
    targets: List of (symbol, market) tuples.
    """
    results = []
    with ThreadPoolExecutor(max_workers=5) as executor:
        future_to_target = {
            executor.submit(build_analysis_payload, sym, mkt, days=days, days_lookback=days_lookback): (sym, mkt)
            for sym, mkt in targets
        }
        
        for future in as_completed(future_to_target):
            sym, mkt = future_to_target[future]
            try:
                data = future.result()
                results.append(data)
            except Exception as e:
                # Log error and append a partial/empty result or skip
                print(f"Failed to fetch bundle for {sym}: {e}")
                results.append({
                    "symbol": sym,
                    "market": mkt,
                    "error": str(e)
                })
                
    return results
