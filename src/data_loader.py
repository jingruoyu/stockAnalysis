import akshare as ak
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta


def get_a_share_price(symbol, days=30, end_date=None):
    """Fetch A-share historical data using AkShare."""
    try:
        end_date_obj = datetime.strptime(end_date, "%Y%m%d") if end_date else datetime.now()
        start_date = (end_date_obj - timedelta(days=days)).strftime("%Y%m%d")
        end_date_str = end_date_obj.strftime("%Y%m%d")

        df = ak.stock_zh_a_hist(symbol=symbol, period="daily", start_date=start_date, end_date=end_date_str)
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
    except Exception as e:
        print(f"Error fetching A-share price for {symbol}: {e}")
        return None


def get_us_hk_price(symbol, days=30, end_date=None):
    """Fetch US/HK historical data using yfinance."""
    try:
        ticker = yf.Ticker(symbol)
        end_date_obj = datetime.strptime(end_date, "%Y-%m-%d") if end_date else datetime.now()
        start_date_obj = end_date_obj - timedelta(days=days)

        hist = ticker.history(
            start=start_date_obj.strftime("%Y-%m-%d"),
            end=(end_date_obj + timedelta(days=1)).strftime("%Y-%m-%d")
        )
        if hist.empty:
            return None
        hist = hist.reset_index()
        hist['Date'] = hist['Date'].dt.strftime('%Y-%m-%d')
        return hist
    except Exception as e:
        print(f"Error fetching US/HK price for {symbol}: {e}")
        return None


def get_latest_news(symbol, market="US", target_date=None, days_lookback=3):
    """Fetch news for a symbol with optional date filtering."""
    news_list = []

    def is_in_range(pub_time_str):
        if not target_date:
            return True
        try:
            if len(pub_time_str) > 10:
                pub_dt = datetime.strptime(pub_time_str[:10], "%Y-%m-%d")
            else:
                pub_dt = datetime.strptime(pub_time_str, "%Y-%m-%d")
            target_dt = datetime.strptime(target_date, "%Y-%m-%d")
            start_dt = target_dt - timedelta(days=days_lookback)
            return start_dt <= pub_dt <= target_dt + timedelta(days=1)
        except Exception:
            return True

    if market == "A":
        try:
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
                        if len(news_list) >= 5:
                            break
        except Exception as e:
            print(f"Error fetching A-share news for {symbol}: {e}")

    else:
        try:
            ticker = yf.Ticker(symbol)
            news = ticker.news or []
            for item in news:
                # Handle new yfinance news structure
                content = item.get('content', {})
                if not content:
                    continue
                    
                pub_date_str = content.get('pubDate', '')
                if pub_date_str:
                    # Convert ISO format to datetime
                    try:
                        pub_dt = datetime.fromisoformat(pub_date_str.replace('Z', '+00:00'))
                        pub_time_str = pub_dt.strftime('%Y-%m-%d %H:%M:%S')
                    except:
                        pub_time_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                else:
                    pub_time_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                
                if is_in_range(pub_time_str):
                    # Get URL from clickThroughUrl or canonicalUrl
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
                    if len(news_list) >= 5:
                        break
        except Exception as e:
            print(f"Error fetching US/HK news for {symbol}: {e}")

    return news_list
