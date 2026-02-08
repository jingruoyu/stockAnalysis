import sqlite3
import json
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional
from pathlib import Path
import pandas as pd

def _utc_now() -> str:
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

def open_db(db_path: str) -> sqlite3.Connection:
    db_file = Path(db_path)
    if db_file.parent:
        db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_file))
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn

def init_db(conn: sqlite3.Connection) -> None:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY,
            run_at TEXT NOT NULL,
            ref_date TEXT
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS symbols (
            id INTEGER PRIMARY KEY,
            symbol TEXT NOT NULL,
            market TEXT NOT NULL,
            UNIQUE(symbol, market)
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS news (
            id INTEGER PRIMARY KEY,
            run_id INTEGER NOT NULL,
            title TEXT,
            summary TEXT,
            publish_time TEXT,
            url TEXT,
            full_text TEXT,
            source TEXT,
            impact_score REAL,
            impact_reasoning TEXT,
            model_name TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE
        );
        """)

        # Add unique constraint on URL to prevent duplicate news
        # If URL is null, use title+publish_time combination
        conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_news_url_unique
        ON news(url) WHERE url IS NOT NULL;
        """)

        conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_news_title_time_unique
        ON news(title, publish_time) WHERE url IS NULL;
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS news_stock_sentiment (
            id INTEGER PRIMARY KEY,
            run_id INTEGER NOT NULL,
            news_id INTEGER NOT NULL,
            symbol_id INTEGER NOT NULL,
            sentiment_score REAL,
            reasoning TEXT,
            affected_targets TEXT,
            model_name TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
            FOREIGN KEY(news_id) REFERENCES news(id) ON DELETE CASCADE,
            FOREIGN KEY(symbol_id) REFERENCES symbols(id) ON DELETE CASCADE,
            UNIQUE(run_id, news_id, symbol_id)
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY,
            run_id INTEGER NOT NULL,
            symbol_id INTEGER NOT NULL,
            ref_date TEXT NOT NULL,
            predicted_range TEXT,
            trend_label TEXT,
            prediction_text TEXT,
            model_name TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
            FOREIGN KEY(symbol_id) REFERENCES symbols(id) ON DELETE CASCADE
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS price_daily (
            id INTEGER PRIMARY KEY,
            symbol_id INTEGER NOT NULL,
            trade_date TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume REAL,
            FOREIGN KEY(symbol_id) REFERENCES symbols(id) ON DELETE CASCADE,
            UNIQUE(symbol_id, trade_date)
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS sectors (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            code TEXT,
            category TEXT,
            source TEXT,
            updated_at TEXT,
            UNIQUE(name, code, category, source)
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS sector_news (
            id INTEGER PRIMARY KEY,
            run_id INTEGER NOT NULL,
            sector_id INTEGER NOT NULL,
            title TEXT,
            summary TEXT,
            publish_time TEXT,
            url TEXT,
            full_text TEXT,
            source TEXT,
            impact_score REAL,
            impact_reasoning TEXT,
            model_name TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
            FOREIGN KEY(sector_id) REFERENCES sectors(id) ON DELETE CASCADE
        );
        """)

        conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_sector_news_url_unique
        ON sector_news(url) WHERE url IS NOT NULL;
        """)

        conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_sector_news_title_time_unique
        ON sector_news(title, publish_time) WHERE url IS NULL;
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS sector_predictions (
            id INTEGER PRIMARY KEY,
            run_id INTEGER NOT NULL,
            sector_id INTEGER NOT NULL,
            ref_date TEXT NOT NULL,
            predicted_range TEXT,
            trend_label TEXT,
            prediction_text TEXT,
            model_name TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
            FOREIGN KEY(sector_id) REFERENCES sectors(id) ON DELETE CASCADE
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS sector_price_daily (
            id INTEGER PRIMARY KEY,
            sector_id INTEGER NOT NULL,
            trade_date TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume REAL,
            FOREIGN KEY(sector_id) REFERENCES sectors(id) ON DELETE CASCADE,
            UNIQUE(sector_id, trade_date)
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS sector_constituents (
            id INTEGER PRIMARY KEY,
            sector_id INTEGER NOT NULL,
            as_of_date TEXT NOT NULL,
            symbol TEXT NOT NULL,
            name TEXT,
            latest_price REAL,
            change_pct REAL,
            FOREIGN KEY(sector_id) REFERENCES sectors(id) ON DELETE CASCADE,
            UNIQUE(sector_id, as_of_date, symbol)
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS sector_rankings (
            id INTEGER PRIMARY KEY,
            run_id INTEGER NOT NULL,
            ref_date TEXT,
            category TEXT NOT NULL,
            name TEXT NOT NULL,
            code TEXT,
            change_pct REAL,
            source TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
            UNIQUE(run_id, category, name, code)
        );
        """)

        conn.execute("CREATE INDEX IF NOT EXISTS idx_news_run_id ON news(run_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sentiment_run_id ON news_stock_sentiment(run_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pred_run_id ON predictions(run_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_price_symbol_date ON price_daily(symbol_id, trade_date);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sector_name ON sectors(name);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sector_news_run_id ON sector_news(run_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sector_news_sector_id ON sector_news(sector_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sector_pred_run_id ON sector_predictions(run_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sector_pred_sector_id ON sector_predictions(sector_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sector_price_sector_date ON sector_price_daily(sector_id, trade_date);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sector_const_sector_date ON sector_constituents(sector_id, as_of_date);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sector_rankings_run_id ON sector_rankings(run_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sector_rankings_category ON sector_rankings(category);")


def upsert_symbol(conn: sqlite3.Connection, symbol: str, market: str) -> int:
    conn.execute(
        "INSERT OR IGNORE INTO symbols(symbol, market) VALUES (?, ?)",
        (symbol, market),
    )
    row = conn.execute(
        "SELECT id FROM symbols WHERE symbol = ? AND market = ?",
        (symbol, market),
    ).fetchone()
    return int(row[0])


def upsert_sector(
    conn: sqlite3.Connection,
    name: str,
    code: Optional[str] = None,
    category: Optional[str] = None,
    source: Optional[str] = None,
    updated_at: Optional[str] = None,
) -> int:
    conn.execute(
        "INSERT OR IGNORE INTO sectors(name, code, category, source, updated_at) VALUES (?, ?, ?, ?, ?)",
        (name, code, category, source, updated_at),
    )
    if updated_at is not None:
        conn.execute(
            """
            UPDATE sectors
               SET updated_at = ?
             WHERE name = ?
               AND code IS ?
               AND category IS ?
               AND source IS ?
            """,
            (updated_at, name, code, category, source),
        )
    row = conn.execute(
        """
        SELECT id FROM sectors
        WHERE name = ?
          AND code IS ?
          AND category IS ?
          AND source IS ?
        """,
        (name, code, category, source),
    ).fetchone()
    return int(row[0])


def get_sector_id(
    conn: sqlite3.Connection,
    name: str,
    code: Optional[str] = None,
    category: Optional[str] = None,
    source: Optional[str] = None,
) -> Optional[int]:
    row = conn.execute(
        """
        SELECT id FROM sectors
        WHERE name = ?
          AND code IS ?
          AND category IS ?
          AND source IS ?
        """,
        (name, code, category, source),
    ).fetchone()
    return int(row[0]) if row else None

def get_symbol_id(conn: sqlite3.Connection, symbol: str, market: str) -> Optional[int]:
    row = conn.execute(
        "SELECT id FROM symbols WHERE symbol = ? AND market = ?",
        (symbol, market),
    ).fetchone()
    return int(row[0]) if row else None

def get_latest_price_date(conn: sqlite3.Connection, symbol_id: int) -> Optional[str]:
    row = conn.execute(
        "SELECT MAX(trade_date) FROM price_daily WHERE symbol_id = ?",
        (symbol_id,)
    ).fetchone()
    return row[0] if row else None

def get_price_history_df(conn: sqlite3.Connection, symbol_id: int, days: int = 30) -> pd.DataFrame:
    query = """
    SELECT trade_date as Date, open as Open, high as High, low as Low, close as Close, volume as Volume
    FROM price_daily 
    WHERE symbol_id = ? 
    ORDER BY trade_date DESC 
    LIMIT ?
    """
    df = pd.read_sql_query(query, conn, params=(symbol_id, days))
    if not df.empty:
        df = df.sort_values('Date').reset_index(drop=True)
    return df

def create_run(conn: sqlite3.Connection, run_at: Optional[str], ref_date: Optional[str]) -> int:
    run_at_value = run_at or _utc_now()
    conn.execute(
        "INSERT INTO runs(run_at, ref_date) VALUES (?, ?)",
        (run_at_value, ref_date),
    )
    row = conn.execute("SELECT last_insert_rowid()").fetchone()
    return int(row[0])


def save_market_news_result(
    db_path: str,
    items: List[Dict[str, Any]],
    run_at: Optional[str] = None,
    ref_date: Optional[str] = None,
    run_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Persist market news into the generic news table.

    This intentionally does not attach news to a specific symbol.
    """
    conn = open_db(db_path)
    try:
        init_db(conn)
        conn.execute("BEGIN IMMEDIATE;")
        active_run_id = run_id or create_run(conn, run_at, ref_date)
        news_ids = insert_news(conn, active_run_id, items or [])
        conn.execute("COMMIT;")
        return {"ok": True, "run_id": active_run_id, "news_count": len(news_ids)}
    except Exception as exc:
        conn.execute("ROLLBACK;")
        return {"ok": False, "error": str(exc)}
    finally:
        conn.close()


def insert_news(
    conn: sqlite3.Connection,
    run_id: int,
    items: Iterable[Dict[str, Any]],
) -> List[int]:
    """Insert news items with deduplication based on URL or title+publish_time."""
    news_ids: List[int] = []
    for item in items:
        url = item.get("url")
        title = item.get("title")
        publish_time = item.get("publish_time")
        
        # Check if news already exists
        existing_id = None
        if url:
            # Check by URL first (most reliable)
            row = conn.execute(
                "SELECT id FROM news WHERE url = ? LIMIT 1",
                (url,)
            ).fetchone()
            if row:
                existing_id = int(row[0])
        elif title and publish_time:
            # Fallback to title+publish_time if no URL
            row = conn.execute(
                "SELECT id FROM news WHERE title = ? AND publish_time = ? LIMIT 1",
                (title, publish_time)
            ).fetchone()
            if row:
                existing_id = int(row[0])
        
        if existing_id:
            # News already exists, update run_id if needed and reuse the ID
            news_ids.append(existing_id)
        else:
            # Insert new news item
            conn.execute(
                """
                INSERT INTO news(
                  run_id, title, summary, publish_time, url, full_text, source,
                  impact_score, impact_reasoning, model_name
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    title,
                    item.get("summary"),
                    publish_time,
                    url,
                    item.get("full_text"),
                    item.get("source"),
                    item.get("impact_score"),
                    item.get("impact_reasoning"),
                    item.get("model_name"),
                ),
            )
            row = conn.execute("SELECT last_insert_rowid()").fetchone()
            news_ids.append(int(row[0]))
    return news_ids


def insert_sector_news(
    conn: sqlite3.Connection,
    run_id: int,
    sector_id: int,
    items: Iterable[Dict[str, Any]],
) -> List[int]:
    news_ids: List[int] = []
    for item in items:
        url = item.get("url")
        title = item.get("title")
        publish_time = item.get("publish_time")

        existing_id = None
        if url:
            row = conn.execute(
                "SELECT id FROM sector_news WHERE url = ? LIMIT 1",
                (url,),
            ).fetchone()
            if row:
                existing_id = int(row[0])
        elif title and publish_time:
            row = conn.execute(
                "SELECT id FROM sector_news WHERE title = ? AND publish_time = ? LIMIT 1",
                (title, publish_time),
            ).fetchone()
            if row:
                existing_id = int(row[0])

        if existing_id:
            news_ids.append(existing_id)
        else:
            conn.execute(
                """
                INSERT INTO sector_news(
                  run_id, sector_id, title, summary, publish_time, url, full_text, source,
                  impact_score, impact_reasoning, model_name
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    sector_id,
                    title,
                    item.get("summary"),
                    publish_time,
                    url,
                    item.get("full_text"),
                    item.get("source"),
                    item.get("impact_score"),
                    item.get("impact_reasoning"),
                    item.get("model_name"),
                ),
            )
            row = conn.execute("SELECT last_insert_rowid()")
            news_ids.append(int(row.fetchone()[0]))
    return news_ids


def insert_news_sentiments(
    conn: sqlite3.Connection,
    run_id: int,
    symbol_id: int,
    news_ids: List[int],
    sentiments: Iterable[Dict[str, Any]],
) -> None:
    for item in sentiments:
        news_index = int(item.get("news_index", -1))
        if news_index < 0 or news_index >= len(news_ids):
            continue
        affected_targets = item.get("affected_targets")
        affected_targets_json = json.dumps(affected_targets, ensure_ascii=False) if affected_targets is not None else None
        conn.execute(
            """
            INSERT OR REPLACE INTO news_stock_sentiment(
              run_id, news_id, symbol_id, sentiment_score, reasoning, affected_targets, model_name
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                news_ids[news_index],
                symbol_id,
                item.get("sentiment_score"),
                item.get("reasoning"),
                affected_targets_json,
                item.get("model_name"),
            ),
        )


def insert_prediction(
    conn: sqlite3.Connection,
    run_id: int,
    symbol_id: int,
    ref_date: Optional[str],
    prediction: Optional[Dict[str, Any]],
) -> None:
    if not prediction:
        return
    conn.execute(
        """
        INSERT INTO predictions(
          run_id, symbol_id, ref_date, predicted_range, trend_label, prediction_text, model_name
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            symbol_id,
            ref_date or prediction.get("ref_date"),
            prediction.get("predicted_range"),
            prediction.get("trend_label"),
            prediction.get("prediction_text"),
            prediction.get("model_name"),
        ),
    )


def insert_sector_prediction(
    conn: sqlite3.Connection,
    run_id: int,
    sector_id: int,
    ref_date: Optional[str],
    prediction: Optional[Dict[str, Any]],
) -> None:
    if not prediction:
        return
    conn.execute(
        """
        INSERT INTO sector_predictions(
          run_id, sector_id, ref_date, predicted_range, trend_label, prediction_text, model_name
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            sector_id,
            ref_date or prediction.get("ref_date"),
            prediction.get("predicted_range"),
            prediction.get("trend_label"),
            prediction.get("prediction_text"),
            prediction.get("model_name"),
        ),
    )


def insert_price_daily(
    conn: sqlite3.Connection,
    symbol_id: int,
    rows: Iterable[Dict[str, Any]],
) -> None:
    for row in rows:
        trade_date = row.get("Date") or row.get("date")
        if not trade_date:
            continue
        conn.execute(
            """
            INSERT OR REPLACE INTO price_daily(
              symbol_id, trade_date, open, high, low, close, volume
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                symbol_id,
                trade_date,
                row.get("Open"),
                row.get("High"),
                row.get("Low"),
                row.get("Close"),
                row.get("Volume"),
            ),
        )


def insert_sector_price_daily(
    conn: sqlite3.Connection,
    sector_id: int,
    rows: Iterable[Dict[str, Any]],
) -> None:
    for row in rows:
        trade_date = row.get("Date") or row.get("date")
        if not trade_date:
            continue
        conn.execute(
            """
            INSERT OR REPLACE INTO sector_price_daily(
              sector_id, trade_date, open, high, low, close, volume
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sector_id,
                trade_date,
                row.get("Open"),
                row.get("High"),
                row.get("Low"),
                row.get("Close"),
                row.get("Volume"),
            ),
        )


def insert_sector_constituents(
    conn: sqlite3.Connection,
    sector_id: int,
    as_of_date: str,
    items: Iterable[Dict[str, Any]],
) -> None:
    for item in items:
        symbol = item.get("symbol") or item.get("code")
        if not symbol:
            continue
        conn.execute(
            """
            INSERT OR REPLACE INTO sector_constituents(
              sector_id, as_of_date, symbol, name, latest_price, change_pct
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                sector_id,
                as_of_date,
                str(symbol),
                item.get("name"),
                item.get("latest_price"),
                item.get("change_pct"),
            ),
        )


def insert_sector_rankings(
    conn: sqlite3.Connection,
    run_id: int,
    ref_date: Optional[str],
    category: str,
    items: Iterable[Dict[str, Any]],
) -> None:
    for item in items:
        name = item.get("name")
        if not name:
            continue
        conn.execute(
            """
            INSERT OR REPLACE INTO sector_rankings(
              run_id, ref_date, category, name, code, change_pct, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                ref_date,
                category,
                name,
                item.get("code"),
                item.get("change_pct"),
                item.get("source"),
            ),
        )


def save_analysis_result(
    db_path: str,
    symbol: str,
    market: str,
    run_at: Optional[str],
    ref_date: Optional[str],
    price_rows: Optional[List[Dict[str, Any]]],
    news: Optional[List[Dict[str, Any]]],
    news_sentiments: Optional[List[Dict[str, Any]]],
    prediction: Optional[Dict[str, Any]],
    run_id: Optional[int] = None,
) -> Dict[str, Any]:
    conn = open_db(db_path)
    try:
        init_db(conn)
        conn.execute("BEGIN IMMEDIATE;")

        symbol_id = upsert_symbol(conn, symbol, market)
        active_run_id = run_id or create_run(conn, run_at, ref_date)

        news_items = news or []
        news_ids = insert_news(conn, active_run_id, news_items)

        if news_sentiments:
            insert_news_sentiments(conn, active_run_id, symbol_id, news_ids, news_sentiments)

        if price_rows:
            insert_price_daily(conn, symbol_id, price_rows)

        insert_prediction(conn, active_run_id, symbol_id, ref_date, prediction)

        conn.execute("COMMIT;")
        return {
            "ok": True,
            "run_id": active_run_id,
            "symbol_id": symbol_id,
            "news_count": len(news_items),
        }
    except Exception as exc:
        conn.execute("ROLLBACK;")
        return {"ok": False, "error": str(exc)}
    finally:
        conn.close()


def save_sector_analysis_result(
    db_path: str,
    sector_name: str,
    sector_code: Optional[str] = None,
    category: Optional[str] = None,
    source: Optional[str] = None,
    run_at: Optional[str] = None,
    ref_date: Optional[str] = None,
    news: Optional[List[Dict[str, Any]]] = None,
    prediction: Optional[Dict[str, Any]] = None,
    run_id: Optional[int] = None,
    updated_at: Optional[str] = None,
    sector_price_rows: Optional[List[Dict[str, Any]]] = None,
    constituents: Optional[List[Dict[str, Any]]] = None,
    rankings: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    conn = open_db(db_path)
    try:
        init_db(conn)
        conn.execute("BEGIN IMMEDIATE;")

        sector_id = upsert_sector(
            conn,
            name=sector_name,
            code=sector_code,
            category=category,
            source=source,
            updated_at=updated_at,
        )
        active_run_id = run_id or create_run(conn, run_at, ref_date)

        news_items = news or []
        insert_sector_news(conn, active_run_id, sector_id, news_items)
        insert_sector_prediction(conn, active_run_id, sector_id, ref_date, prediction)

        if sector_price_rows:
            insert_sector_price_daily(conn, sector_id, sector_price_rows)

        if constituents:
            effective_date = ref_date or datetime.utcnow().strftime("%Y-%m-%d")
            insert_sector_constituents(conn, sector_id, effective_date, constituents)

        if rankings:
            insert_sector_rankings(conn, active_run_id, ref_date, category or "unknown", rankings)

        conn.execute("COMMIT;")
        return {
            "ok": True,
            "run_id": active_run_id,
            "sector_id": sector_id,
            "news_count": len(news_items),
            "sector_price_count": len(sector_price_rows or []),
            "constituents_count": len(constituents or []),
            "rankings_count": len(rankings or []),
        }
    except Exception as exc:
        conn.execute("ROLLBACK;")
        return {"ok": False, "error": str(exc)}
    finally:
        conn.close()
