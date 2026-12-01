"""
ETFTrends - ETF Scanner
=======================

Main ETFTrends market-data pipeline.

Workflow:

    universe.py
        |
        v
    price history
        |
        v
    technical calculations
        |
        v
    etf_data.py
        |
        v
    scoring.py
        |
        v
    trend classification
        |
        v
    database.py

Streamlit pages should NOT call yfinance directly.
They should read the calculated results from SQLite.
"""


from __future__ import annotations

from concurrent.futures import (
    ThreadPoolExecutor,
    as_completed,
)

import time

from datetime import datetime
from typing import Any
import math
import traceback

import pandas as pd
import yfinance as yf

from core.database import (
    complete_scan,
    fail_scan,
    initialize_database,
    save_etf_state,
    start_scan,
)

from core.etf_data import get_etf_data

from core.scoring import (
    build_score_summary,
    calculate_etf_score,
)

from core.universe import get_etf_tickers


# ============================================================
# SETTINGS
# ============================================================

HISTORY_PERIOD = "2y"
HISTORY_INTERVAL = "1d"

MINIMUM_HISTORY_ROWS = 200

# Bulk price-download settings
DOWNLOAD_BATCH_SIZE = 25
DOWNLOAD_THREADS = True
DOWNLOAD_TIMEOUT = 30
DOWNLOAD_RETRIES = 2

# ETF profile retrieval settings
PROFILE_WORKERS = 6
PROFILE_RETRIES = 2
PROFILE_RETRY_DELAY = 1.0


# ============================================================
# HELPERS
# ============================================================

def _safe_float(
    value: Any,
    default: float | None = None,
) -> float | None:
    """
    Safely convert a value to float.
    """

    if value is None:
        return default

    try:
        result = float(value)

        if math.isnan(result):
            return default

        return result

    except (TypeError, ValueError):
        return default


def _timestamp() -> str:
    """
    Return local timestamp for database records.
    """

    return datetime.now().isoformat(
        sep=" ",
        timespec="seconds",
    )

# ============================================================
# BATCH HELPERS
# ============================================================

def chunked(
    values: list[str],
    size: int,
) -> list[list[str]]:
    """
    Split values into fixed-size batches.
    """

    return [
        values[index:index + size]
        for index in range(
            0,
            len(values),
            size,
        )
    ]


def normalize_history(
    history: pd.DataFrame,
) -> pd.DataFrame:
    """
    Normalize one ticker's historical price DataFrame.
    """

    if history is None:
        return pd.DataFrame()

    if not isinstance(
        history,
        pd.DataFrame,
    ):
        return pd.DataFrame()

    if history.empty:
        return pd.DataFrame()

    history = history.copy()

    if isinstance(
        history.columns,
        pd.MultiIndex,
    ):

        if history.columns.nlevels == 2:

            level_zero = set(
                history.columns.get_level_values(
                    0
                )
            )

            level_one = set(
                history.columns.get_level_values(
                    1
                )
            )

            price_columns = {
                "Open",
                "High",
                "Low",
                "Close",
                "Volume",
            }

            if price_columns.intersection(
                level_zero
            ):
                history.columns = (
                    history.columns
                    .get_level_values(0)
                )

            elif price_columns.intersection(
                level_one
            ):
                history.columns = (
                    history.columns
                    .get_level_values(1)
                )

    if "Close" not in history.columns:
        return pd.DataFrame()

    history["Close"] = pd.to_numeric(
        history["Close"],
        errors="coerce",
    )

    history = history.dropna(
        subset=["Close"]
    )

    return history


def extract_ticker_history(
    batch_data: pd.DataFrame,
    ticker: str,
) -> pd.DataFrame:
    """
    Extract one ticker from a multi-ticker download.
    """

    if (
        batch_data is None
        or not isinstance(
            batch_data,
            pd.DataFrame,
        )
        or batch_data.empty
    ):
        return pd.DataFrame()

    ticker = ticker.strip().upper()

    if not isinstance(
        batch_data.columns,
        pd.MultiIndex,
    ):
        return normalize_history(
            batch_data
        )

    level_zero = set(
        str(value)
        for value in batch_data.columns.get_level_values(
            0
        )
    )

    level_one = set(
        str(value)
        for value in batch_data.columns.get_level_values(
            1
        )
    )

    try:

        if ticker in level_zero:

            ticker_data = batch_data[
                ticker
            ].copy()

        elif ticker in level_one:

            ticker_data = batch_data.xs(
                ticker,
                axis=1,
                level=1,
            ).copy()

        else:

            return pd.DataFrame()

    except (
        KeyError,
        ValueError,
    ):

        return pd.DataFrame()

    return normalize_history(
        ticker_data
    )


def download_history_batch(
    tickers: list[str],
) -> dict[str, pd.DataFrame]:
    """
    Download one batch of ETF histories.

    Missing symbols are retried individually.
    """

    histories: dict[
        str,
        pd.DataFrame,
    ] = {}

    clean_tickers = [
        str(ticker).strip().upper()
        for ticker in tickers
        if str(ticker).strip()
    ]

    if not clean_tickers:
        return histories

    batch_data = pd.DataFrame()

    for attempt in range(
        1,
        DOWNLOAD_RETRIES + 1,
    ):

        try:

            batch_data = yf.download(
                tickers=clean_tickers,
                period=HISTORY_PERIOD,
                interval=HISTORY_INTERVAL,
                group_by="ticker",
                auto_adjust=True,
                repair=False,
                keepna=False,
                progress=False,
                threads=DOWNLOAD_THREADS,
                timeout=DOWNLOAD_TIMEOUT,
                multi_level_index=True,
            )

            if (
                isinstance(
                    batch_data,
                    pd.DataFrame,
                )
                and not batch_data.empty
            ):
                break

        except Exception:

            batch_data = pd.DataFrame()

        if attempt < DOWNLOAD_RETRIES:
            time.sleep(
                float(attempt)
            )

    for ticker in clean_tickers:

        history = extract_ticker_history(
            batch_data,
            ticker,
        )

        if not history.empty:

            histories[ticker] = history

    missing = [
        ticker
        for ticker in clean_tickers
        if ticker not in histories
    ]

    # Retry only missing tickers individually.
    for ticker in missing:

        try:

            history = download_history(
                ticker
            )

            history = normalize_history(
                history
            )

            if not history.empty:
                histories[ticker] = history

        except Exception:
            pass

    return histories


def download_all_histories(
    tickers: list[str],
    verbose: bool = True,
) -> dict[str, pd.DataFrame]:
    """
    Download historical prices in batches.
    """

    histories: dict[
        str,
        pd.DataFrame,
    ] = {}

    batches = chunked(
        tickers,
        DOWNLOAD_BATCH_SIZE,
    )

    if verbose:

        print(
            f"Downloading price history "
            f"in {len(batches)} batches..."
        )

    for batch_number, batch in enumerate(
        batches,
        start=1,
    ):

        if verbose:

            print(
                f"  Price batch "
                f"{batch_number}/{len(batches)} "
                f"({len(batch)} ETFs)"
            )

        batch_histories = (
            download_history_batch(
                batch
            )
        )

        histories.update(
            batch_histories
        )

    return histories

# ============================================================
# DOWNLOAD PRICE HISTORY
# ============================================================

def download_history(
    ticker: str,
) -> pd.DataFrame:
    """
    Download daily adjusted ETF price history.

    Two years gives enough history for:
    - 200-day SMA
    - RSI
    - MACD
    - 1-year performance
    """

    ticker = ticker.strip().upper()

    data = yf.download(
        ticker,
        period=HISTORY_PERIOD,
        interval=HISTORY_INTERVAL,
        auto_adjust=True,
        progress=False,
        threads=False,
        multi_level_index=False,
    )

    if data is None:
        return pd.DataFrame()

    if not isinstance(data, pd.DataFrame):
        return pd.DataFrame()

    if data.empty:
        return pd.DataFrame()

    data = data.copy()

    # Remove rows without closing prices.
    if "Close" in data.columns:

        data = data.dropna(
            subset=["Close"]
        )

    return data

# ============================================================
# ETF PROFILE RETRIEVAL
# ============================================================

def get_etf_profile_with_retry(
    ticker: str,
) -> dict:
    """
    Retrieve one ETF profile with limited retries.
    """

    ticker = ticker.strip().upper()

    last_error: Exception | None = None

    for attempt in range(
        1,
        PROFILE_RETRIES + 1,
    ):

        try:

            return get_etf_data(
                ticker
            )

        except Exception as exc:

            last_error = exc

            if attempt < PROFILE_RETRIES:

                time.sleep(
                    PROFILE_RETRY_DELAY
                    * attempt
                )

    if last_error is not None:
        raise last_error

    raise RuntimeError(
        f"Unable to retrieve profile for {ticker}."
    )


def download_all_profiles(
    tickers: list[str],
    verbose: bool = True,
) -> tuple[
    dict[str, dict],
    dict[str, str],
]:
    """
    Download ETF profiles concurrently.

    Returns:
        profiles_by_ticker
        errors_by_ticker
    """

    profiles: dict[
        str,
        dict,
    ] = {}

    errors: dict[
        str,
        str,
    ] = {}

    if verbose:

        print(
            f"Downloading ETF profiles "
            f"with {PROFILE_WORKERS} workers..."
        )

    with ThreadPoolExecutor(
        max_workers=PROFILE_WORKERS
    ) as executor:

        future_map = {
            executor.submit(
                get_etf_profile_with_retry,
                ticker,
            ): ticker
            for ticker in tickers
        }

        completed = 0

        for future in as_completed(
            future_map
        ):

            ticker = future_map[
                future
            ]

            completed += 1

            try:

                profiles[ticker] = (
                    future.result()
                )

            except Exception as exc:

                errors[ticker] = str(
                    exc
                )

            if (
                verbose
                and (
                    completed % 10 == 0
                    or completed
                    == len(tickers)
                )
            ):

                print(
                    f"  Profiles: "
                    f"{completed}/{len(tickers)}"
                )

    return profiles, errors

# ============================================================
# SIMPLE MOVING AVERAGES
# ============================================================

def calculate_sma(
    close: pd.Series,
    period: int,
) -> float | None:
    """
    Calculate the latest simple moving average.
    """

    if close is None:
        return None

    clean = pd.to_numeric(
        close,
        errors="coerce",
    ).dropna()

    if len(clean) < period:
        return None

    value = clean.rolling(
        window=period,
    ).mean().iloc[-1]

    return _safe_float(value)


# ============================================================
# RSI
# ============================================================

def calculate_rsi(
    close: pd.Series,
    period: int = 14,
) -> float | None:
    """
    Calculate latest RSI using Wilder-style smoothing.
    """

    clean = pd.to_numeric(
        close,
        errors="coerce",
    ).dropna()

    if len(clean) <= period:
        return None

    delta = clean.diff()

    gain = delta.clip(
        lower=0
    )

    loss = -delta.clip(
        upper=0
    )

    avg_gain = gain.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()

    latest_gain = _safe_float(
        avg_gain.iloc[-1]
    )

    latest_loss = _safe_float(
        avg_loss.iloc[-1]
    )

    if (
        latest_gain is None
        or latest_loss is None
    ):
        return None

    if latest_loss == 0:

        if latest_gain > 0:
            return 100.0

        return 50.0

    rs = latest_gain / latest_loss

    rsi = 100 - (
        100 / (1 + rs)
    )

    return _safe_float(rsi)


# ============================================================
# MACD
# ============================================================

def calculate_macd(
    close: pd.Series,
) -> tuple[
    float | None,
    float | None,
]:
    """
    Calculate latest MACD and signal values.

    Uses:
        fast EMA   = 12
        slow EMA   = 26
        signal EMA = 9
    """

    clean = pd.to_numeric(
        close,
        errors="coerce",
    ).dropna()

    if len(clean) < 35:
        return None, None

    ema_12 = clean.ewm(
        span=12,
        adjust=False,
    ).mean()

    ema_26 = clean.ewm(
        span=26,
        adjust=False,
    ).mean()

    macd_series = (
        ema_12 - ema_26
    )

    signal_series = macd_series.ewm(
        span=9,
        adjust=False,
    ).mean()

    return (
        _safe_float(
            macd_series.iloc[-1]
        ),
        _safe_float(
            signal_series.iloc[-1]
        ),
    )


# ============================================================
# PERIOD RETURN
# ============================================================

def calculate_return(
    close: pd.Series,
    trading_days: int,
) -> float | None:
    """
    Calculate approximate period return using trading days.

    Returns decimal values.

    Example:
        0.05 = +5%
    """

    clean = pd.to_numeric(
        close,
        errors="coerce",
    ).dropna()

    if len(clean) <= trading_days:
        return None

    current = _safe_float(
        clean.iloc[-1]
    )

    previous = _safe_float(
        clean.iloc[
            -trading_days - 1
        ]
    )

    if (
        current is None
        or previous is None
        or previous == 0
    ):
        return None

    return (
        current / previous
    ) - 1


# ============================================================
# TECHNICAL SNAPSHOT
# ============================================================

def calculate_technicals(
    history: pd.DataFrame,
) -> dict:
    """
    Calculate technical metrics required by ETFTrends.
    """

    if history.empty:
        raise ValueError(
            "Price history is empty."
        )

    if "Close" not in history.columns:
        raise ValueError(
            "Price history does not contain Close."
        )

    close = pd.to_numeric(
        history["Close"],
        errors="coerce",
    ).dropna()

    if len(close) < MINIMUM_HISTORY_ROWS:

        raise ValueError(
            f"Only {len(close)} price rows available. "
            f"At least {MINIMUM_HISTORY_ROWS} are required."
        )

    price = _safe_float(
        close.iloc[-1]
    )

    sma_50 = calculate_sma(
        close,
        50,
    )

    sma_200 = calculate_sma(
        close,
        200,
    )

    rsi = calculate_rsi(
        close,
        14,
    )

    macd, macd_signal = (
        calculate_macd(
            close
        )
    )

    # Approximate trading-day periods.
    return_1m = calculate_return(
        close,
        21,
    )

    return_3m = calculate_return(
        close,
        63,
    )

    return_6m = calculate_return(
        close,
        126,
    )

    return_1y = calculate_return(
        close,
        252,
    )

    return {
        "price": price,
        "sma_50": sma_50,
        "sma_200": sma_200,
        "rsi": rsi,
        "macd": macd,
        "macd_signal": (
            macd_signal
        ),
        "return_1m": (
            return_1m
        ),
        "return_3m": (
            return_3m
        ),
        "return_6m": (
            return_6m
        ),
        "return_1y": (
            return_1y
        ),
    }


# ============================================================
# TREND STATE
# ============================================================

def determine_trend_state(
    *,
    price: float | None,
    sma_50: float | None,
    sma_200: float | None,
    rsi: float | None,
) -> str:
    """
    Classify the current ETF trend.

    States match the visual language carried over from
    TickerTrends:

        Strong Bullish
        Bullish
        Accumulation
        Extended
        Weakening
        Bearish
    """

    price = _safe_float(price)
    sma_50 = _safe_float(
        sma_50
    )
    sma_200 = _safe_float(
        sma_200
    )
    rsi = _safe_float(rsi)

    if (
        price is None
        or sma_50 is None
        or sma_200 is None
    ):
        return "Unknown"

    # --------------------------------------------------------
    # BEARISH
    # --------------------------------------------------------

    if (
        price < sma_50
        and price < sma_200
        and sma_50 < sma_200
    ):
        return "Bearish"

    # --------------------------------------------------------
    # WEAKENING
    # --------------------------------------------------------

    if (
        price < sma_50
        and price >= sma_200
    ):
        return "Weakening"

    # --------------------------------------------------------
    # ACCUMULATION
    # --------------------------------------------------------

    if (
        price >= sma_50
        and price < sma_200
    ):
        return "Accumulation"

    # --------------------------------------------------------
    # EXTENDED
    # --------------------------------------------------------

    if (
        price > sma_50
        and price > sma_200
        and rsi is not None
        and rsi >= 70
    ):
        return "Extended"

    # --------------------------------------------------------
    # STRONG BULLISH
    # --------------------------------------------------------

    if (
        price > sma_50
        and sma_50 > sma_200
        and (
            rsi is None
            or 50 <= rsi < 70
        )
    ):
        return "Strong Bullish"

    # --------------------------------------------------------
    # BULLISH
    # --------------------------------------------------------

    if (
        price >= sma_200
        and sma_50 >= sma_200
    ):
        return "Bullish"

    return "Weakening"

# ============================================================
# BUILD ETF STATE FROM PRELOADED DATA
# ============================================================

def build_etf_state(
    ticker: str,
    history: pd.DataFrame,
    profile: dict,
) -> dict:
    """
    Build one ETF state from preloaded history and profile data.
    """

    ticker = ticker.strip().upper()

    if history is None or history.empty:

        raise RuntimeError(
            f"No usable price history returned for {ticker}."
        )

    technicals = calculate_technicals(
        history
    )

    price = technicals.get(
        "price"
    )

    scores = calculate_etf_score(
        price=price,
        sma_50=technicals.get(
            "sma_50"
        ),
        sma_200=technicals.get(
            "sma_200"
        ),
        rsi=technicals.get(
            "rsi"
        ),
        macd=technicals.get(
            "macd"
        ),
        macd_signal=technicals.get(
            "macd_signal"
        ),
        return_1m=technicals.get(
            "return_1m"
        ),
        return_3m=technicals.get(
            "return_3m"
        ),
        return_6m=technicals.get(
            "return_6m"
        ),
        return_1y=technicals.get(
            "return_1y"
        ),
        expense_ratio=profile.get(
            "expense_ratio"
        ),
        total_assets=profile.get(
            "total_assets"
        ),
        average_volume=profile.get(
            "average_volume"
        ),
    )

    score_summary = build_score_summary(
        scores
    )

    trend_state = determine_trend_state(
        price=price,
        sma_50=technicals.get(
            "sma_50"
        ),
        sma_200=technicals.get(
            "sma_200"
        ),
        rsi=technicals.get(
            "rsi"
        ),
    )

    return {
        "ticker": ticker,

        "fund_name":
            profile.get("fund_name"),

        "category":
            profile.get("category"),

        "asset_class":
            profile.get("asset_class"),

        "issuer":
            profile.get("issuer"),

        "price": price,

        "nav":
            profile.get("nav"),

        "sma_50":
            technicals.get("sma_50"),

        "sma_200":
            technicals.get("sma_200"),

        "rsi":
            technicals.get("rsi"),

        "macd":
            technicals.get("macd"),

        "macd_signal":
            technicals.get(
                "macd_signal"
            ),

        "return_1m":
            technicals.get(
                "return_1m"
            ),

        "return_3m":
            technicals.get(
                "return_3m"
            ),

        "return_6m":
            technicals.get(
                "return_6m"
            ),

        "return_1y":
            technicals.get(
                "return_1y"
            ),

        "expense_ratio":
            profile.get(
                "expense_ratio"
            ),

        "dividend_yield":
            profile.get(
                "dividend_yield"
            ),

        "total_assets":
            profile.get(
                "total_assets"
            ),

        "average_volume":
            profile.get(
                "average_volume"
            ),

        "trend_score":
            score_summary.get(
                "trend_score"
            ),

        "momentum_score":
            score_summary.get(
                "momentum_score"
            ),

        "performance_score":
            score_summary.get(
                "performance_score"
            ),

        "quality_score":
            score_summary.get(
                "quality_score"
            ),

        "total_score":
            score_summary.get(
                "total_score"
            ),

        "score_rating":
            score_summary.get(
                "rating"
            ),

        "trend_state":
            trend_state,

        "fifty_two_week_high":
            profile.get(
                "fifty_two_week_high"
            ),

        "fifty_two_week_low":
            profile.get(
                "fifty_two_week_low"
            ),

        "last_updated":
            _timestamp(),
    }

# ============================================================
# SCAN ONE ETF
# ============================================================

def scan_etf(
    ticker: str,
) -> dict:
    """
    Scan one ETF.

    Retained for individual testing and fallback use.
    """

    ticker = ticker.strip().upper()

    history = download_history(
        ticker
    )

    profile = (
        get_etf_profile_with_retry(
            ticker
        )
    )

    return build_etf_state(
        ticker=ticker,
        history=history,
        profile=profile,
    )

    # --------------------------------------------------------
    # TECHNICALS
    # --------------------------------------------------------

    technicals = calculate_technicals(
        history
    )

    # --------------------------------------------------------
    # ETF PROFILE
    # --------------------------------------------------------

    profile = get_etf_data(
        ticker
    )

    # Prefer history close for scoring because all technical
    # calculations came from the same adjusted price series.
    price = technicals.get(
        "price"
    )

    # --------------------------------------------------------
    # SCORE
    # --------------------------------------------------------

    scores = calculate_etf_score(
        price=price,
        sma_50=technicals.get(
            "sma_50"
        ),
        sma_200=technicals.get(
            "sma_200"
        ),
        rsi=technicals.get(
            "rsi"
        ),
        macd=technicals.get(
            "macd"
        ),
        macd_signal=technicals.get(
            "macd_signal"
        ),
        return_1m=technicals.get(
            "return_1m"
        ),
        return_3m=technicals.get(
            "return_3m"
        ),
        return_6m=technicals.get(
            "return_6m"
        ),
        return_1y=technicals.get(
            "return_1y"
        ),
        expense_ratio=profile.get(
            "expense_ratio"
        ),
        total_assets=profile.get(
            "total_assets"
        ),
        average_volume=profile.get(
            "average_volume"
        ),
    )

    score_summary = build_score_summary(
        scores
    )

    # --------------------------------------------------------
    # TREND STATE
    # --------------------------------------------------------

    trend_state = determine_trend_state(
        price=price,
        sma_50=technicals.get(
            "sma_50"
        ),
        sma_200=technicals.get(
            "sma_200"
        ),
        rsi=technicals.get(
            "rsi"
        ),
    )

    # --------------------------------------------------------
    # DATABASE STATE
    # --------------------------------------------------------

    state = {
        "ticker": ticker,

        "fund_name":
            profile.get(
                "fund_name"
            ),

        "category":
            profile.get(
                "category"
            ),

        "asset_class":
            profile.get(
                "asset_class"
            ),

        "issuer":
            profile.get(
                "issuer"
            ),

        "price": price,

        "nav":
            profile.get(
                "nav"
            ),

        "sma_50":
            technicals.get(
                "sma_50"
            ),

        "sma_200":
            technicals.get(
                "sma_200"
            ),

        "rsi":
            technicals.get(
                "rsi"
            ),

        "macd":
            technicals.get(
                "macd"
            ),

        "macd_signal":
            technicals.get(
                "macd_signal"
            ),

        "return_1m":
            technicals.get(
                "return_1m"
            ),

        "return_3m":
            technicals.get(
                "return_3m"
            ),

        "return_6m":
            technicals.get(
                "return_6m"
            ),

        "return_1y":
            technicals.get(
                "return_1y"
            ),

        "expense_ratio":
            profile.get(
                "expense_ratio"
            ),

        "dividend_yield":
            profile.get(
                "dividend_yield"
            ),

        "total_assets":
            profile.get(
                "total_assets"
            ),

        "average_volume":
            profile.get(
                "average_volume"
            ),

        "trend_score":
            score_summary.get(
                "trend_score"
            ),

        "momentum_score":
            score_summary.get(
                "momentum_score"
            ),

        "performance_score":
            score_summary.get(
                "performance_score"
            ),

        "quality_score":
            score_summary.get(
                "quality_score"
            ),

        "total_score":
            score_summary.get(
                "total_score"
            ),

        "score_rating":
            score_summary.get(
                "rating"
            ),

        "trend_state":
            trend_state,

        "fifty_two_week_high":
            profile.get(
                "fifty_two_week_high"
            ),

        "fifty_two_week_low":
            profile.get(
                "fifty_two_week_low"
            ),

        "last_updated":
            _timestamp(),
    }

    return state


# ============================================================
# OPTIMIZED UNIVERSE SCAN
# ============================================================

def scan_universe(
    verbose: bool = True,
) -> dict:
    """
    Scan the full ETF universe using:

    - batched historical-price downloads
    - concurrent ETF-profile retrieval
    - sequential calculations and SQLite writes
    """

    initialize_database()

    tickers = get_etf_tickers()

    if not tickers:

        raise RuntimeError(
            "ETF universe is empty."
        )

    scan_id = start_scan(
        len(tickers)
    )

    successful = 0
    failed = 0

    results: list[dict] = []
    errors: list[dict] = []

    scan_started = time.perf_counter()

    if verbose:

        print()
        print(
            "ETFTrends Optimized Universe Scan"
        )
        print("=" * 72)

        print(
            f"ETFs to scan: {len(tickers)}"
        )

        print()

    try:

        # ----------------------------------------------------
        # BULK PRICE HISTORY
        # ----------------------------------------------------

        histories = download_all_histories(
            tickers=tickers,
            verbose=verbose,
        )

        if verbose:

            print(
                f"Price histories loaded: "
                f"{len(histories)}/{len(tickers)}"
            )

            print()

        # ----------------------------------------------------
        # CONCURRENT ETF PROFILES
        # ----------------------------------------------------

        profiles, profile_errors = (
            download_all_profiles(
                tickers=tickers,
                verbose=verbose,
            )
        )

        if verbose:

            print(
                f"ETF profiles loaded: "
                f"{len(profiles)}/{len(tickers)}"
            )

            print()

        # ----------------------------------------------------
        # CALCULATE AND SAVE
        # ----------------------------------------------------

        for index, ticker in enumerate(
            tickers,
            start=1,
        ):

            if verbose:

                print(
                    f"[{index:03}/{len(tickers):03}] "
                    f"{ticker:<6}",
                    end=" ",
                    flush=True,
                )

            try:

                history = histories.get(
                    ticker
                )

                if (
                    history is None
                    or history.empty
                ):

                    raise RuntimeError(
                        "No usable historical price data."
                    )

                profile = profiles.get(
                    ticker
                )

                if profile is None:

                    profile_error = (
                        profile_errors.get(
                            ticker,
                            "ETF profile unavailable.",
                        )
                    )

                    raise RuntimeError(
                        profile_error
                    )

                state = build_etf_state(
                    ticker=ticker,
                    history=history,
                    profile=profile,
                )

                # Keep SQLite writes on the main thread.
                save_etf_state(
                    state
                )

                successful += 1

                results.append(
                    state
                )

                if verbose:

                    total_score = (
                        state.get(
                            "total_score"
                        )
                    )

                    trend = (
                        state.get(
                            "trend_state"
                        )
                    )

                    score_text = (
                        f"{float(total_score):5.1f}"
                        if total_score
                        is not None
                        else "    —"
                    )

                    print(
                        f"{score_text}  {trend}"
                    )

            except Exception as exc:

                failed += 1

                error_record = {
                    "ticker": ticker,
                    "error": str(exc),
                }

                errors.append(
                    error_record
                )

                if verbose:

                    print(
                        f"FAILED - {exc}"
                    )

        complete_scan(
            scan_id=scan_id,
            successful_etfs=successful,
            failed_etfs=failed,
        )

    except Exception as exc:

        fail_scan(
            scan_id=scan_id,
            error_message=str(exc),
            successful_etfs=successful,
            failed_etfs=failed,
        )

        raise

    elapsed_seconds = (
        time.perf_counter()
        - scan_started
    )

    return {
        "scan_id": scan_id,
        "total": len(tickers),
        "successful": successful,
        "failed": failed,
        "results": results,
        "errors": errors,
        "elapsed_seconds": round(
            elapsed_seconds,
            1,
        ),
        "price_histories_loaded": len(
            histories
        ),
        "profiles_loaded": len(
            profiles
        ),
    }


# ============================================================
# MODULE TEST
# ============================================================

if __name__ == "__main__":

    try:

        result = scan_universe(
            verbose=True
        )

        print()
        print("=" * 72)
        print("Scan Complete")
        print("=" * 72)

        print(
            f"Total:       {result['total']}"
        )

        print(
            f"Successful:  {result['successful']}"
        )

        print(
            f"Failed:      {result['failed']}"
        )

        print(
            f"Price data:  "
            f"{result['price_histories_loaded']}"
        )

        print(
            f"Profiles:    "
            f"{result['profiles_loaded']}"
        )

        print(
            f"Elapsed:     "
            f"{result['elapsed_seconds']:.1f} seconds"
        )

        if result["errors"]:

            print()
            print("Errors")
            print("-" * 72)

            for error in result["errors"]:

                print(
                    f"{error['ticker']}: "
                    f"{error['error']}"
                )

    except Exception:

        print()
        print("ETFTrends scan failed:")
        print()

        traceback.print_exc()