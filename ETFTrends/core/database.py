"""
ETFTrends - SQLite Database
===========================

Persistent storage for ETFTrends.

Architecture:

    scanner.py
        |
        v
    database.py
        |
        v
    data/etftrends.db
        ^
        |
    Streamlit pages

Tables:
    etf_states
    scan_history
    watchlist
    state_changes

The database module does NOT:
- call yfinance
- calculate technical indicators
- calculate scores
- determine trend states
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
import sqlite3


# ============================================================
# PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "etftrends.db"


# ============================================================
# DATE / TIME
# ============================================================

def current_timestamp() -> str:
    """
    Return a database-friendly local timestamp.
    """

    return datetime.now().isoformat(
        sep=" ",
        timespec="seconds",
    )


# ============================================================
# CONNECTION
# ============================================================

def get_connection() -> sqlite3.Connection:
    """
    Open a SQLite connection.

    Row factory allows rows to behave like dictionaries.
    """

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30,
    )

    connection.row_factory = sqlite3.Row

    return connection


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def initialize_database() -> None:
    """
    Create the ETFTrends database and required tables.
    """

    with get_connection() as connection:

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS etf_states (
                ticker TEXT PRIMARY KEY,

                fund_name TEXT,
                category TEXT,
                asset_class TEXT,
                issuer TEXT,

                price REAL,
                nav REAL,

                sma_50 REAL,
                sma_200 REAL,

                rsi REAL,
                macd REAL,
                macd_signal REAL,

                return_1m REAL,
                return_3m REAL,
                return_6m REAL,
                return_1y REAL,

                expense_ratio REAL,
                dividend_yield REAL,
                total_assets REAL,
                average_volume REAL,

                trend_score REAL,
                momentum_score REAL,
                performance_score REAL,
                quality_score REAL,
                total_score REAL,

                score_rating TEXT,
                trend_state TEXT,

                fifty_two_week_high REAL,
                fifty_two_week_low REAL,

                last_updated TEXT
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                started_at TEXT NOT NULL,
                completed_at TEXT,

                status TEXT NOT NULL,

                total_etfs INTEGER DEFAULT 0,
                successful_etfs INTEGER DEFAULT 0,
                failed_etfs INTEGER DEFAULT 0,

                error_message TEXT
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS watchlist (
                ticker TEXT PRIMARY KEY,
                added_at TEXT NOT NULL,
                notes TEXT
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS state_changes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                ticker TEXT NOT NULL,

                previous_state TEXT,
                new_state TEXT,

                previous_score REAL,
                new_score REAL,

                changed_at TEXT NOT NULL,

                acknowledged INTEGER NOT NULL DEFAULT 0
            )
            """
        )

        # Helpful indexes

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_etf_states_category
            ON etf_states(category)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_etf_states_trend
            ON etf_states(trend_state)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_etf_states_score
            ON etf_states(total_score)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_state_changes_ticker
            ON state_changes(ticker)
            """
        )

        connection.commit()


# ============================================================
# NORMALIZE DATABASE VALUE
# ============================================================

def _db_value(
    value: Any,
) -> Any:
    """
    Convert values to SQLite-safe representations.

    Handles NumPy scalar-like values without importing NumPy.
    """

    if value is None:
        return None

    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass

    return value


# ============================================================
# GET ETF STATE
# ============================================================

def get_etf_state(
    ticker: str,
) -> dict | None:
    """
    Return the current database record for one ETF.
    """

    ticker = ticker.strip().upper()

    with get_connection() as connection:

        row = connection.execute(
            """
            SELECT *
            FROM etf_states
            WHERE ticker = ?
            """,
            (ticker,),
        ).fetchone()

    if row is None:
        return None

    return dict(row)


# ============================================================
# GET ALL ETF STATES
# ============================================================

def get_all_etf_states() -> list[dict]:
    """
    Return all current ETF records.

    Highest scoring ETFs are returned first.
    """

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT *
            FROM etf_states
            ORDER BY
                total_score DESC,
                ticker ASC
            """
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


# ============================================================
# GET STATES BY CATEGORY
# ============================================================

def get_etf_states_by_category(
    category: str,
) -> list[dict]:
    """
    Return ETF states for a category.
    """

    if not category:
        return get_all_etf_states()

    if category.strip().lower() == "all":
        return get_all_etf_states()

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT *
            FROM etf_states
            WHERE LOWER(category) = LOWER(?)
            ORDER BY
                total_score DESC,
                ticker ASC
            """,
            (category.strip(),),
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


# ============================================================
# SAVE ETF STATE
# ============================================================

def save_etf_state(
    state: dict,
) -> None:
    """
    Insert or update the latest state for one ETF.

    Also records a state-change event when trend_state changes.
    """

    ticker = str(
        state.get("ticker", "")
    ).strip().upper()

    if not ticker:
        raise ValueError(
            "ETF state must contain a ticker."
        )

    previous = get_etf_state(
        ticker
    )

    timestamp = (
        state.get("last_updated")
        or current_timestamp()
    )

    fields = {
        "ticker": ticker,

        "fund_name":
            state.get("fund_name"),

        "category":
            state.get("category"),

        "asset_class":
            state.get("asset_class"),

        "issuer":
            state.get("issuer"),

        "price":
            state.get("price"),

        "nav":
            state.get("nav"),

        "sma_50":
            state.get("sma_50"),

        "sma_200":
            state.get("sma_200"),

        "rsi":
            state.get("rsi"),

        "macd":
            state.get("macd"),

        "macd_signal":
            state.get("macd_signal"),

        "return_1m":
            state.get("return_1m"),

        "return_3m":
            state.get("return_3m"),

        "return_6m":
            state.get("return_6m"),

        "return_1y":
            state.get("return_1y"),

        "expense_ratio":
            state.get("expense_ratio"),

        "dividend_yield":
            state.get("dividend_yield"),

        "total_assets":
            state.get("total_assets"),

        "average_volume":
            state.get("average_volume"),

        "trend_score":
            state.get("trend_score"),

        "momentum_score":
            state.get("momentum_score"),

        "performance_score":
            state.get("performance_score"),

        "quality_score":
            state.get("quality_score"),

        "total_score":
            state.get("total_score"),

        "score_rating":
            state.get("score_rating"),

        "trend_state":
            state.get("trend_state"),

        "fifty_two_week_high":
            state.get("fifty_two_week_high"),

        "fifty_two_week_low":
            state.get("fifty_two_week_low"),

        "last_updated":
            timestamp,
    }

    columns = list(
        fields.keys()
    )

    values = [
        _db_value(fields[column])
        for column in columns
    ]

    placeholders = ", ".join(
        "?"
        for _ in columns
    )

    update_columns = [
        column
        for column in columns
        if column != "ticker"
    ]

    update_clause = ", ".join(
        f"{column} = excluded.{column}"
        for column in update_columns
    )

    sql = f"""
        INSERT INTO etf_states (
            {", ".join(columns)}
        )
        VALUES (
            {placeholders}
        )
        ON CONFLICT(ticker)
        DO UPDATE SET
            {update_clause}
    """

    with get_connection() as connection:

        connection.execute(
            sql,
            values,
        )

        # ----------------------------------------------------
        # RECORD TREND CHANGE
        # ----------------------------------------------------

        if previous is not None:

            previous_state = previous.get(
                "trend_state"
            )

            new_state = fields.get(
                "trend_state"
            )

            if (
                previous_state
                and new_state
                and previous_state != new_state
            ):

                connection.execute(
                    """
                    INSERT INTO state_changes (
                        ticker,
                        previous_state,
                        new_state,
                        previous_score,
                        new_score,
                        changed_at,
                        acknowledged
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        ticker,
                        previous_state,
                        new_state,
                        previous.get(
                            "total_score"
                        ),
                        fields.get(
                            "total_score"
                        ),
                        timestamp,
                    ),
                )

        connection.commit()


# ============================================================
# DELETE ETF STATE
# ============================================================

def delete_etf_state(
    ticker: str,
) -> None:
    """
    Delete an ETF from the current-state table.
    """

    ticker = ticker.strip().upper()

    with get_connection() as connection:

        connection.execute(
            """
            DELETE FROM etf_states
            WHERE ticker = ?
            """,
            (ticker,),
        )

        connection.commit()


# ============================================================
# SCAN HISTORY
# ============================================================

def start_scan(
    total_etfs: int,
) -> int:
    """
    Create a scan-history record.

    Returns the new scan ID.
    """

    with get_connection() as connection:

        cursor = connection.execute(
            """
            INSERT INTO scan_history (
                started_at,
                status,
                total_etfs,
                successful_etfs,
                failed_etfs
            )
            VALUES (?, ?, ?, 0, 0)
            """,
            (
                current_timestamp(),
                "running",
                int(total_etfs),
            ),
        )

        connection.commit()

        return int(
            cursor.lastrowid
        )


def complete_scan(
    scan_id: int,
    successful_etfs: int,
    failed_etfs: int,
) -> None:
    """
    Mark a scan as successfully completed.
    """

    with get_connection() as connection:

        connection.execute(
            """
            UPDATE scan_history
            SET
                completed_at = ?,
                status = ?,
                successful_etfs = ?,
                failed_etfs = ?
            WHERE id = ?
            """,
            (
                current_timestamp(),
                "completed",
                int(successful_etfs),
                int(failed_etfs),
                int(scan_id),
            ),
        )

        connection.commit()


def fail_scan(
    scan_id: int,
    error_message: str,
    successful_etfs: int = 0,
    failed_etfs: int = 0,
) -> None:
    """
    Mark an entire scan as failed.
    """

    with get_connection() as connection:

        connection.execute(
            """
            UPDATE scan_history
            SET
                completed_at = ?,
                status = ?,
                successful_etfs = ?,
                failed_etfs = ?,
                error_message = ?
            WHERE id = ?
            """,
            (
                current_timestamp(),
                "failed",
                int(successful_etfs),
                int(failed_etfs),
                str(error_message),
                int(scan_id),
            ),
        )

        connection.commit()


def get_last_completed_scan() -> dict | None:
    """
    Return the most recently completed scan.
    """

    with get_connection() as connection:

        row = connection.execute(
            """
            SELECT *
            FROM scan_history
            WHERE status = 'completed'
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()

    if row is None:
        return None

    return dict(row)


def get_scan_history(
    limit: int = 20,
) -> list[dict]:
    """
    Return recent scan records.
    """

    limit = max(
        1,
        int(limit),
    )

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT *
            FROM scan_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


# ============================================================
# LATEST DATA TIMESTAMP
# ============================================================

def get_latest_data_timestamp() -> str | None:
    """
    Return the newest ETF update timestamp.
    """

    with get_connection() as connection:

        row = connection.execute(
            """
            SELECT MAX(last_updated) AS latest
            FROM etf_states
            """
        ).fetchone()

    if row is None:
        return None

    return row["latest"]

# ============================================================
# WATCHLIST
# ============================================================

def add_to_watchlist(
    ticker: str,
    notes: str | None = None,
) -> None:
    """
    Add an ETF to the watchlist.
    """

    ticker = ticker.strip().upper()

    if not ticker:
        raise ValueError(
            "Ticker cannot be blank."
        )

    with get_connection() as connection:

        connection.execute(
            """
            INSERT INTO watchlist (
                ticker,
                added_at,
                notes
            )
            VALUES (?, ?, ?)
            ON CONFLICT(ticker)
            DO UPDATE SET
                notes = excluded.notes
            """,
            (
                ticker,
                current_timestamp(),
                notes,
            ),
        )

        connection.commit()


def remove_from_watchlist(
    ticker: str,
) -> None:
    """
    Remove an ETF from the watchlist.
    """

    ticker = ticker.strip().upper()

    with get_connection() as connection:

        connection.execute(
            """
            DELETE FROM watchlist
            WHERE ticker = ?
            """,
            (ticker,),
        )

        connection.commit()


def get_watchlist() -> list[dict]:
    """
    Return watchlisted ETFs joined with current ETF data.
    """

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT
                w.ticker,
                w.added_at,
                w.notes,
                e.fund_name,
                e.category,
                e.asset_class,
                e.price,
                e.total_score,
                e.score_rating,
                e.trend_state,
                e.last_updated
            FROM watchlist w
            LEFT JOIN etf_states e
                ON e.ticker = w.ticker
            ORDER BY w.added_at DESC
            """
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


def is_watchlisted(
    ticker: str,
) -> bool:
    """
    Return True when an ETF is on the watchlist.
    """

    ticker = ticker.strip().upper()

    with get_connection() as connection:

        row = connection.execute(
            """
            SELECT 1
            FROM watchlist
            WHERE ticker = ?
            LIMIT 1
            """,
            (ticker,),
        ).fetchone()

    return row is not None


# ============================================================
# STATE CHANGES
# ============================================================

def get_unacknowledged_changes() -> list[dict]:
    """
    Return watchlisted ETFs joined with current ETF data.
    """

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT *
            FROM state_changes
            WHERE acknowledged = 0
            ORDER BY changed_at DESC
            """
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


def acknowledge_change(
    change_id: int,
) -> None:
    """
    Mark one state change as acknowledged.
    """

    with get_connection() as connection:

        connection.execute(
            """
            UPDATE state_changes
            SET acknowledged = 1
            WHERE id = ?
            """,
            (int(change_id),),
        )

        connection.commit()


def acknowledge_all_changes() -> None:
    """
    Mark all state changes as acknowledged.
    """

    with get_connection() as connection:

        connection.execute(
            """
            UPDATE state_changes
            SET acknowledged = 1
            WHERE acknowledged = 0
            """
        )

        connection.commit()


# ============================================================
# DATABASE SUMMARY
# ============================================================

def get_database_summary() -> dict:
    """
    Return basic ETFTrends database statistics.
    """

    with get_connection() as connection:

        etf_count = connection.execute(
            """
            SELECT COUNT(*) AS count
            FROM etf_states
            """
        ).fetchone()["count"]

        watchlist_count = connection.execute(
            """
            SELECT COUNT(*) AS count
            FROM watchlist
            """
        ).fetchone()["count"]

        change_count = connection.execute(
            """
            SELECT COUNT(*) AS count
            FROM state_changes
            WHERE acknowledged = 0
            """
        ).fetchone()["count"]

        scan_count = connection.execute(
            """
            SELECT COUNT(*) AS count
            FROM scan_history
            """
        ).fetchone()["count"]

    return {
        "database_path": str(
            DATABASE_PATH
        ),
        "etf_count": etf_count,
        "watchlist_count": watchlist_count,
        "unacknowledged_changes": change_count,
        "scan_count": scan_count,
        "latest_data": (
            get_latest_data_timestamp()
        ),
    }


# ============================================================
# 200-DAY MA WATCHLIST
# ============================================================

MA_WATCHLIST_TABLE = "ma_watchlist"


def init_watchlist_table():
    """
    Create the 200-day MA watchlist table if it does not exist.

    This uses a separate table name so it does not conflict with
    any existing ETFTrends watchlist table.
    """

    conn = get_connection()

    try:
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {MA_WATCHLIST_TABLE} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL UNIQUE,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()

    finally:
        conn.close()


def add_to_watchlist(symbol: str) -> bool:
    """
    Add an ETF to the 200-day MA watchlist.

    Returns:
        True  if the ETF was added
        False if it was already present or the symbol was blank
    """

    symbol = symbol.strip().upper()

    if not symbol:
        return False

    init_watchlist_table()
    conn = get_connection()

    try:
        cursor = conn.execute(
            f"""
            INSERT OR IGNORE INTO {MA_WATCHLIST_TABLE} (symbol)
            VALUES (?)
            """,
            (symbol,),
        )
        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


def remove_from_watchlist(symbol: str) -> bool:
    """
    Remove an ETF from the 200-day MA watchlist.
    """

    symbol = symbol.strip().upper()

    if not symbol:
        return False

    init_watchlist_table()
    conn = get_connection()

    try:
        cursor = conn.execute(
            f"""
            DELETE FROM {MA_WATCHLIST_TABLE}
            WHERE symbol = ?
            """,
            (symbol,),
        )
        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


def get_watchlist() -> list[str]:
    """
    Return the ETF symbols in the 200-day MA watchlist.
    """

    init_watchlist_table()
    conn = get_connection()

    try:
        cursor = conn.execute(
            f"""
            SELECT symbol
            FROM {MA_WATCHLIST_TABLE}
            ORDER BY symbol
            """
        )

        return [row[0] for row in cursor.fetchall()]

    finally:
        conn.close()


def is_in_watchlist(symbol: str) -> bool:
    """
    Return True when an ETF is in the 200-day MA watchlist.
    """

    symbol = symbol.strip().upper()

    if not symbol:
        return False

    init_watchlist_table()
    conn = get_connection()

    try:
        cursor = conn.execute(
            f"""
            SELECT 1
            FROM {MA_WATCHLIST_TABLE}
            WHERE symbol = ?
            LIMIT 1
            """,
            (symbol,),
        )

        return cursor.fetchone() is not None

    finally:
        conn.close()


def clear_watchlist() -> int:
    """
    Remove all ETFs from the 200-day MA watchlist.

    Returns the number of rows removed.
    """

    init_watchlist_table()
    conn = get_connection()

    try:
        cursor = conn.execute(
            f"DELETE FROM {MA_WATCHLIST_TABLE}"
        )
        conn.commit()

        return cursor.rowcount

    finally:
        conn.close()

# ============================================================
# MODULE TEST
# ============================================================

if __name__ == "__main__":

    print()
    print("ETFTrends Database Test")
    print("=" * 60)

    initialize_database()

    print()
    print(
        f"Database: {DATABASE_PATH}"
    )

    print()
    print("Tables initialized successfully.")

    print()
    print("Database Summary")
    print("-" * 60)

    summary = get_database_summary()

    for key, value in summary.items():

        print(
            f"{key:25} {value}"
        )