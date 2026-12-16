"""
ETFTrends Turnaround Opportunity Screener

Finds ETFs trading a configurable percentage below their 52-week highs,
then evaluates whether each ETF is still declining or beginning to turn.

Required packages:
    pandas
    numpy
    yfinance
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable, Optional

import numpy as np
import pandas as pd
import yfinance as yf


TRADING_DAYS_52_WEEK = 252
TRADING_DAYS_6_MONTH = 126
TRADING_DAYS_3_MONTH = 63
TRADING_DAYS_1_MONTH = 21

REQUIRED_HISTORY_DAYS = 210


# ---------------------------------------------------------------------------
# GENERAL HELPERS
# ---------------------------------------------------------------------------

def normalize_tickers(tickers: Iterable[str]) -> list[str]:
    """
    Clean, uppercase, and deduplicate ticker symbols while preserving order.
    """
    cleaned: list[str] = []
    seen: set[str] = set()

    for ticker in tickers:
        symbol = str(ticker).strip().upper()

        if not symbol or symbol in seen:
            continue

        cleaned.append(symbol)
        seen.add(symbol)

    return cleaned


def safe_float(value, default: float = np.nan) -> float:
    """
    Convert a value to float without raising an exception.
    """
    try:
        if pd.isna(value):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def calculate_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """
    Calculate Wilder-style RSI using exponentially weighted averages.
    """
    close = pd.to_numeric(close, errors="coerce")
    delta = close.diff()

    gains = delta.clip(lower=0.0)
    losses = -delta.clip(upper=0.0)

    average_gain = gains.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False,
    ).mean()

    average_loss = losses.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False,
    ).mean()

    relative_strength = average_gain / average_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + relative_strength))

    # When there are gains and no losses, RSI should be 100.
    rsi = rsi.where(average_loss != 0, 100.0)

    # When there are neither gains nor losses, use a neutral RSI.
    flat_market = (average_gain == 0) & (average_loss == 0)
    rsi = rsi.where(~flat_market, 50.0)

    return rsi


def percentage_return(
    close: pd.Series,
    trading_days: int,
) -> float:
    """
    Calculate percentage return over a specified number of trading sessions.
    """
    close = close.dropna()

    if len(close) <= trading_days:
        return np.nan

    starting_price = safe_float(close.iloc[-(trading_days + 1)])
    current_price = safe_float(close.iloc[-1])

    if not np.isfinite(starting_price) or starting_price <= 0:
        return np.nan

    return ((current_price / starting_price) - 1) * 100


def percentage_difference(current: float, reference: float) -> float:
    """
    Return current price's percentage difference from a reference price.
    """
    if not np.isfinite(current):
        return np.nan

    if not np.isfinite(reference) or reference <= 0:
        return np.nan

    return ((current / reference) - 1) * 100


def recovery_required(current_price: float, prior_high: float) -> float:
    """
    Calculate the gain required to return from current price to prior high.
    """
    if not np.isfinite(current_price) or current_price <= 0:
        return np.nan

    if not np.isfinite(prior_high) or prior_high <= 0:
        return np.nan

    return ((prior_high / current_price) - 1) * 100


# ---------------------------------------------------------------------------
# YFINANCE DATA HANDLING
# ---------------------------------------------------------------------------

def download_etf_history(
    tickers: Iterable[str],
    period: str = "2y",
    interval: str = "1d",
) -> pd.DataFrame:
    """
    Download price history for multiple ETFs in one request.

    auto_adjust=False is intentional so the 52-week high and current-price
    comparison use the same unadjusted price basis.
    """
    symbols = normalize_tickers(tickers)

    if not symbols:
        return pd.DataFrame()

    data = yf.download(
        tickers=symbols,
        period=period,
        interval=interval,
        auto_adjust=False,
        actions=False,
        group_by="column",
        threads=True,
        progress=False,
    )

    if data is None or data.empty:
        return pd.DataFrame()

    data = data.sort_index()
    data = data[~data.index.duplicated(keep="last")]

    return data


def extract_ticker_history(
    downloaded_data: pd.DataFrame,
    ticker: str,
) -> pd.DataFrame:
    """
    Extract one ticker's OHLCV history from either a single-ticker or
    multi-ticker yfinance DataFrame.
    """
    if downloaded_data is None or downloaded_data.empty:
        return pd.DataFrame()

    ticker = ticker.upper()

    if not isinstance(downloaded_data.columns, pd.MultiIndex):
        history = downloaded_data.copy()
    else:
        first_level = downloaded_data.columns.get_level_values(0)
        second_level = downloaded_data.columns.get_level_values(1)

        if ticker in second_level:
            history = downloaded_data.xs(
                ticker,
                axis=1,
                level=1,
                drop_level=True,
            ).copy()
        elif ticker in first_level:
            history = downloaded_data.xs(
                ticker,
                axis=1,
                level=0,
                drop_level=True,
            ).copy()
        else:
            return pd.DataFrame()

    history.columns = [
        str(column).strip().title()
        for column in history.columns
    ]

    required_columns = ["Open", "High", "Low", "Close", "Volume"]

    for column in required_columns:
        if column not in history.columns:
            history[column] = np.nan

    history = history[required_columns]
    history = history.apply(pd.to_numeric, errors="coerce")
    history = history.dropna(subset=["Close"])

    return history


# ---------------------------------------------------------------------------
# TURNAROUND CALCULATIONS
# ---------------------------------------------------------------------------

def calculate_turnaround_status(metrics: dict) -> str:
    """
    Classify the ETF based on current price and trend confirmation.
    """
    price = metrics["current_price"]
    ma20 = metrics["ma20"]
    ma50 = metrics["ma50"]
    ma200 = metrics["ma200"]
    ma20_slope_pct = metrics["ma20_slope_pct"]
    ma50_slope_pct = metrics["ma50_slope_pct"]
    return_1m = metrics["return_1m_pct"]
    rsi = metrics["rsi14"]
    recent_low = metrics["recent_20d_low"]
    previous_low = metrics["previous_20d_low"]

    above_20 = np.isfinite(ma20) and price > ma20
    above_50 = np.isfinite(ma50) and price > ma50
    above_200 = np.isfinite(ma200) and price > ma200

    ma20_rising = np.isfinite(ma20_slope_pct) and ma20_slope_pct > 0
    ma50_rising = np.isfinite(ma50_slope_pct) and ma50_slope_pct > 0
    positive_1m = np.isfinite(return_1m) and return_1m > 0
    healthy_rsi = np.isfinite(rsi) and rsi >= 45

    new_recent_low = (
        np.isfinite(recent_low)
        and np.isfinite(previous_low)
        and recent_low < previous_low
    )

    if above_50 and above_200 and ma50_rising:
        return "Confirmed Turnaround"

    if above_20 and above_50 and ma20_rising and positive_1m:
        return "Improving"

    if above_20 and ma20_rising and positive_1m and healthy_rsi:
        return "Early Turnaround"

    if new_recent_low and not above_20 and not above_50:
        return "Still Falling"

    return "Deep Value - Unconfirmed"


def calculate_opportunity_score(metrics: dict) -> float:
    """
    Calculate a 0-100 turnaround opportunity score.

    Scoring:
        Drawdown opportunity:          25 points
        Short-term reversal:           20 points
        Intermediate improvement:      25 points
        Long-term confirmation:        20 points
        Volume confirmation:           10 points
    """
    score = 0.0

    drawdown_pct = metrics["drawdown_pct"]
    price = metrics["current_price"]
    ma20 = metrics["ma20"]
    ma50 = metrics["ma50"]
    ma200 = metrics["ma200"]
    ma20_slope_pct = metrics["ma20_slope_pct"]
    ma50_slope_pct = metrics["ma50_slope_pct"]
    return_1m = metrics["return_1m_pct"]
    rsi = metrics["rsi14"]
    rsi_change = metrics["rsi_change_5d"]
    volume_ratio = metrics["volume_ratio_20d"]
    latest_return = metrics["latest_daily_return_pct"]

    # 1. Drawdown opportunity: maximum 25 points.
    #
    # At -30%, award 12 points.
    # Increase gradually to a maximum of 25 points at -55%.
    # The cap prevents the most damaged ETF from dominating automatically.
    if np.isfinite(drawdown_pct) and drawdown_pct <= -30:
        drawdown_depth = min(abs(drawdown_pct), 55)
        score += 12 + ((drawdown_depth - 30) / 25) * 13

    # 2. Short-term reversal: maximum 20 points.
    if np.isfinite(ma20) and price > ma20:
        score += 6

    if np.isfinite(return_1m) and return_1m > 0:
        score += 5

    if np.isfinite(rsi_change) and rsi_change > 0:
        score += 4

    if np.isfinite(rsi) and 40 <= rsi <= 65:
        score += 5
    elif np.isfinite(rsi) and 35 <= rsi < 40:
        score += 2

    # 3. Intermediate trend: maximum 25 points.
    if np.isfinite(ma50) and price > ma50:
        score += 9

    if np.isfinite(ma50_slope_pct) and ma50_slope_pct > 0:
        score += 8

    if np.isfinite(ma20) and np.isfinite(ma50) and ma20 > ma50:
        score += 8

    # 4. Long-term confirmation: maximum 20 points.
    if np.isfinite(ma200):
        distance_from_200 = percentage_difference(price, ma200)

        if price > ma200:
            score += 14
        elif -5 <= distance_from_200 <= 0:
            score += 10
        elif -10 <= distance_from_200 < -5:
            score += 6
        elif -20 <= distance_from_200 < -10:
            score += 3

        if np.isfinite(ma50) and ma50 > ma200:
            score += 6
        elif np.isfinite(ma50_slope_pct) and ma50_slope_pct > 0:
            score += 3

    # 5. Volume confirmation: maximum 10 points.
    if (
        np.isfinite(volume_ratio)
        and np.isfinite(latest_return)
        and latest_return > 0
    ):
        if volume_ratio >= 1.50:
            score += 10
        elif volume_ratio >= 1.20:
            score += 7
        elif volume_ratio >= 1.00:
            score += 4

    return round(min(max(score, 0), 100), 1)


def analyze_etf(
    ticker: str,
    history: pd.DataFrame,
    minimum_drawdown_pct: float = 30.0,
) -> Optional[dict]:
    """
    Calculate turnaround metrics for one ETF.

    Returns None if:
        - There is insufficient history.
        - The ETF does not meet the minimum drawdown requirement.
    """
    if history is None or history.empty:
        return None

    history = history.copy()
    history = history.dropna(subset=["Close"])

    if len(history) < REQUIRED_HISTORY_DAYS:
        return None

    close = history["Close"].astype(float)
    high = history["High"].astype(float)
    low = history["Low"].astype(float)
    volume = history["Volume"].astype(float)

    current_price = safe_float(close.iloc[-1])

    high_52_week = safe_float(
        high.tail(TRADING_DAYS_52_WEEK).max()
    )

    low_52_week = safe_float(
        low.tail(TRADING_DAYS_52_WEEK).min()
    )

    drawdown_pct = percentage_difference(
        current_price,
        high_52_week,
    )

    if not np.isfinite(drawdown_pct):
        return None

    if drawdown_pct > -abs(minimum_drawdown_pct):
        return None

    ma20_series = close.rolling(20).mean()
    ma50_series = close.rolling(50).mean()
    ma200_series = close.rolling(200).mean()

    rsi_series = calculate_rsi(close, period=14)

    ma20 = safe_float(ma20_series.iloc[-1])
    ma50 = safe_float(ma50_series.iloc[-1])
    ma200 = safe_float(ma200_series.iloc[-1])

    ma20_previous = (
        safe_float(ma20_series.iloc[-6])
        if len(ma20_series.dropna()) >= 6
        else np.nan
    )

    ma50_previous = (
        safe_float(ma50_series.iloc[-11])
        if len(ma50_series.dropna()) >= 11
        else np.nan
    )

    ma20_slope_pct = percentage_difference(
        ma20,
        ma20_previous,
    )

    ma50_slope_pct = percentage_difference(
        ma50,
        ma50_previous,
    )

    rsi14 = safe_float(rsi_series.iloc[-1])

    rsi_previous = (
        safe_float(rsi_series.iloc[-6])
        if len(rsi_series.dropna()) >= 6
        else np.nan
    )

    rsi_change_5d = (
        rsi14 - rsi_previous
        if np.isfinite(rsi14) and np.isfinite(rsi_previous)
        else np.nan
    )

    average_volume_20d = safe_float(volume.tail(20).mean())
    latest_volume = safe_float(volume.iloc[-1])

    volume_ratio_20d = (
        latest_volume / average_volume_20d
        if np.isfinite(average_volume_20d) and average_volume_20d > 0
        else np.nan
    )

    latest_daily_return_pct = (
        percentage_difference(
            safe_float(close.iloc[-1]),
            safe_float(close.iloc[-2]),
        )
        if len(close) >= 2
        else np.nan
    )

    recent_20d_low = safe_float(low.tail(20).min())

    previous_20d_low = np.nan

    if len(low) >= 40:
        previous_20d_low = safe_float(
            low.iloc[-40:-20].min()
        )

    metrics = {
        "ticker": ticker.upper(),
        "as_of_date": history.index[-1].date().isoformat(),
        "current_price": current_price,
        "high_52_week": high_52_week,
        "low_52_week": low_52_week,
        "drawdown_pct": drawdown_pct,
        "recovery_required_pct": recovery_required(
            current_price,
            high_52_week,
        ),
        "return_1m_pct": percentage_return(
            close,
            TRADING_DAYS_1_MONTH,
        ),
        "return_3m_pct": percentage_return(
            close,
            TRADING_DAYS_3_MONTH,
        ),
        "return_6m_pct": percentage_return(
            close,
            TRADING_DAYS_6_MONTH,
        ),
        "ma20": ma20,
        "ma50": ma50,
        "ma200": ma200,
        "distance_from_ma20_pct": percentage_difference(
            current_price,
            ma20,
        ),
        "distance_from_ma50_pct": percentage_difference(
            current_price,
            ma50,
        ),
        "distance_from_ma200_pct": percentage_difference(
            current_price,
            ma200,
        ),
        "ma20_slope_pct": ma20_slope_pct,
        "ma50_slope_pct": ma50_slope_pct,
        "rsi14": rsi14,
        "rsi_change_5d": rsi_change_5d,
        "latest_volume": latest_volume,
        "average_volume_20d": average_volume_20d,
        "volume_ratio_20d": volume_ratio_20d,
        "latest_daily_return_pct": latest_daily_return_pct,
        "recent_20d_low": recent_20d_low,
        "previous_20d_low": previous_20d_low,
        "above_ma20": bool(
            np.isfinite(ma20) and current_price > ma20
        ),
        "above_ma50": bool(
            np.isfinite(ma50) and current_price > ma50
        ),
        "above_ma200": bool(
            np.isfinite(ma200) and current_price > ma200
        ),
    }

    metrics["turnaround_status"] = calculate_turnaround_status(
        metrics
    )

    metrics["opportunity_score"] = calculate_opportunity_score(
        metrics
    )

    return metrics


def screen_turnaround_etfs(
    tickers: Iterable[str],
    minimum_drawdown_pct: float = 30.0,
    period: str = "2y",
) -> pd.DataFrame:
    """
    Screen a collection of ETFs for turnaround opportunities.

    Parameters
    ----------
    tickers:
        ETF symbols to screen.

    minimum_drawdown_pct:
        Minimum percentage below the 52-week high. For example, 30 means
        the ETF must be at least 30% below its 52-week high.

    period:
        Historical-data period passed to yfinance. Two years provides enough
        data for the 200-day moving average and 52-week-high calculation.

    Returns
    -------
    pandas.DataFrame
        Qualified ETFs sorted by opportunity score.
    """
    symbols = normalize_tickers(tickers)

    if not symbols:
        return pd.DataFrame()

    downloaded_data = download_etf_history(
        tickers=symbols,
        period=period,
        interval="1d",
    )

    if downloaded_data.empty:
        return pd.DataFrame()

    results: list[dict] = []

    for ticker in symbols:
        try:
            history = extract_ticker_history(
                downloaded_data=downloaded_data,
                ticker=ticker,
            )

            result = analyze_etf(
                ticker=ticker,
                history=history,
                minimum_drawdown_pct=minimum_drawdown_pct,
            )

            if result is not None:
                results.append(result)

        except Exception as exc:
            print(f"Turnaround scan failed for {ticker}: {exc}")

    if not results:
        return pd.DataFrame()

    result_df = pd.DataFrame(results)

    status_order = {
        "Confirmed Turnaround": 1,
        "Improving": 2,
        "Early Turnaround": 3,
        "Deep Value - Unconfirmed": 4,
        "Still Falling": 5,
    }

    result_df["status_sort"] = (
        result_df["turnaround_status"]
        .map(status_order)
        .fillna(99)
    )

    result_df = result_df.sort_values(
        by=[
            "opportunity_score",
            "status_sort",
            "drawdown_pct",
        ],
        ascending=[False, True, True],
    )

    result_df = result_df.drop(
        columns=["status_sort"],
        errors="ignore",
    )

    result_df = result_df.reset_index(drop=True)

    return result_df


# ---------------------------------------------------------------------------
# SQLITE ETF UNIVERSE HELPERS
# ---------------------------------------------------------------------------

def get_etf_tickers_from_database(
    database_path: str | Path,
    table_name: str = "etfs",
    ticker_column: str = "ticker",
    active_column: Optional[str] = None,
) -> list[str]:
    """
    Load the ETF universe from SQLite.

    Change table_name, ticker_column, and active_column to match your
    existing ETFTrends database.

    If active_column is provided, only rows where that column equals 1
    will be returned.
    """
    database_path = Path(database_path)

    if not database_path.exists():
        raise FileNotFoundError(
            f"ETFTrends database was not found: {database_path}"
        )

    query = f"""
        SELECT DISTINCT {ticker_column}
        FROM {table_name}
        WHERE {ticker_column} IS NOT NULL
          AND TRIM({ticker_column}) <> ''
    """

    if active_column:
        query += f" AND {active_column} = 1"

    query += f" ORDER BY {ticker_column}"

    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(query).fetchall()

    return normalize_tickers(row[0] for row in rows)


def run_database_turnaround_screen(
    database_path: str | Path,
    minimum_drawdown_pct: float = 30.0,
    table_name: str = "etfs",
    ticker_column: str = "ticker",
    active_column: Optional[str] = None,
) -> pd.DataFrame:
    """
    Load ETF tickers from SQLite and run the complete turnaround screen.
    """
    tickers = get_etf_tickers_from_database(
        database_path=database_path,
        table_name=table_name,
        ticker_column=ticker_column,
        active_column=active_column,
    )

    return screen_turnaround_etfs(
        tickers=tickers,
        minimum_drawdown_pct=minimum_drawdown_pct,
        period="2y",
    )


# --------------------------------------------------------------------------L DATABASE SAVE FUNCTION
# ---------------------------------------------------------------------------

def save_turnaround_results(
    results: pd.DataFrame,
    database_path: str | Path,
    table_name: str = "turnaround_scan_results",
) -> int:
    """
    Replace the saved turnaround scan with the latest results.

    Returns the number of saved rows.
    """
    if results is None or results.empty:
        return 0

    database_path = Path(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    results_to_save = results.copy()
    results_to_save["scanned_at"] = pd.Timestamp.now().isoformat(
        timespec="seconds"
    )

    with sqlite3.connect(database_path) as connection:
        results_to_save.to_sql(
            name=table_name,
            con=connection,
            if_exists="replace",
            index=False,
        )

    return len(results_to_save)


# ---------------------------------------------------------------------------
# DIRECT TEST
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    test_tickers = [
        "SPY",
        "QQQ",
        "IWM",
        "ARKK",
        "XLE",
        "XLK",
        "XBI",
        "KWEB",
        "ICLN",
        "EEM",
        "TLT",
        "GDX",
    ]

    scan = screen_turnaround_etfs(
        tickers=test_tickers,
        minimum_drawdown_pct=30.0,
    )

    if scan.empty:
        print("No ETFs currently meet the turnaround criteria.")
    else:
        display_columns = [
            "ticker",
            "current_price",
            "high_52_week",
            "drawdown_pct",
            "recovery_required_pct",
            "return_1m_pct",
            "rsi14",
            "distance_from_ma50_pct",
            "distance_from_ma200_pct",
            "turnaround_status",
            "opportunity_score",
        ]

        print(
            scan[display_columns].to_string(
                index=False,
                float_format=lambda value: f"{value:,.2f}",
            )
        )