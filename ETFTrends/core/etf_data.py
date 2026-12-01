"""
ETFTrends - ETF Data
====================

Retrieves and normalizes ETF-specific information.

Responsibilities:
- ETF profile information
- current market information
- expense ratio where available
- dividend yield
- assets
- average volume
- NAV
- 52-week range

This module DOES NOT:
- calculate technical indicators
- calculate ETF scores
- determine trend states
- write to SQLite

Those responsibilities belong to:
    technicals.py
    scoring.py
    trend_state.py
    scanner.py / database.py
"""

from __future__ import annotations

from typing import Any

import math
import pandas as pd
import yfinance as yf

from core.universe import (
    get_etf,
    get_etf_category,
    get_etf_name,
)


# ============================================================
# HELPERS
# ============================================================

def _safe_float(
    value: Any,
    default: float | None = None,
) -> float | None:
    """
    Convert a value to float safely.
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


def _safe_int(
    value: Any,
    default: int | None = None,
) -> int | None:
    """
    Convert a value to integer safely.
    """

    number = _safe_float(value)

    if number is None:
        return default

    return int(number)


def _safe_string(
    value: Any,
    default: str = "",
) -> str:
    """
    Convert a value to a cleaned string.
    """

    if value is None:
        return default

    value = str(value).strip()

    return value or default


def _first_value(
    *values: Any,
) -> Any:
    """
    Return the first non-empty value.
    """

    for value in values:

        if value is None:
            continue

        if isinstance(value, str):
            if value.strip():
                return value

        else:
            return value

    return None


# ============================================================
# YFINANCE INFO
# ============================================================

def _get_info(
    ticker_object: yf.Ticker,
) -> dict:
    """
    Safely retrieve the standard yfinance info dictionary.

    Returns an empty dictionary when unavailable.
    """

    try:
        info = ticker_object.info

        if isinstance(info, dict):
            return info

    except Exception:
        pass

    return {}


# ============================================================
# FAST INFO
# ============================================================

def _get_fast_info(
    ticker_object: yf.Ticker,
) -> dict:
    """
    Retrieve selected FastInfo values safely.
    """

    result: dict[str, Any] = {}

    try:
        fast = ticker_object.fast_info

        keys = [
            "last_price",
            "previous_close",
            "open",
            "day_high",
            "day_low",
            "last_volume",
            "three_month_average_volume",
            "ten_day_average_volume",
            "year_high",
            "year_low",
            "year_change",
            "fifty_day_average",
            "two_hundred_day_average",
            "market_cap",
        ]

        for key in keys:
            try:
                result[key] = fast[key]
            except Exception:
                result[key] = None

    except Exception:
        pass

    return result


# ============================================================
# FUND DATA
# ============================================================

def _get_fund_data(
    ticker_object: yf.Ticker,
) -> dict:
    """
    Retrieve selected fields from yfinance FundsData.

    Fields vary by ETF, so every access is protected.
    """

    result: dict[str, Any] = {
        "description": "",
        "fund_overview": {},
        "fund_operations": None,
        "asset_classes": {},
        "sector_weightings": {},
    }

    try:
        funds = ticker_object.funds_data
    except Exception:
        return result

    # --------------------------------------------------------
    # DESCRIPTION
    # --------------------------------------------------------

    try:
        result["description"] = (
            funds.description or ""
        )
    except Exception:
        pass

    # --------------------------------------------------------
    # FUND OVERVIEW
    # --------------------------------------------------------

    try:
        overview = funds.fund_overview

        if isinstance(overview, dict):
            result["fund_overview"] = overview

    except Exception:
        pass

    # --------------------------------------------------------
    # FUND OPERATIONS
    # --------------------------------------------------------

    try:
        operations = funds.fund_operations

        if isinstance(operations, pd.DataFrame):
            result["fund_operations"] = operations

    except Exception:
        pass

    # --------------------------------------------------------
    # ASSET CLASSES
    # --------------------------------------------------------

    try:
        asset_classes = funds.asset_classes

        if isinstance(asset_classes, dict):
            result["asset_classes"] = asset_classes

    except Exception:
        pass

    # --------------------------------------------------------
    # SECTOR WEIGHTINGS
    # --------------------------------------------------------

    try:
        sectors = funds.sector_weightings

        if isinstance(sectors, dict):
            result["sector_weightings"] = sectors

    except Exception:
        pass

    return result


# ============================================================
# FUND OPERATIONS LOOKUP
# ============================================================

def _find_operation_value(
    operations: pd.DataFrame | None,
    search_terms: list[str],
) -> float | None:
    """
    Search yfinance fund_operations for a particular metric.

    This is intentionally defensive because ETF operation
    tables can differ between funds and yfinance versions.
    """

    if operations is None:
        return None

    if not isinstance(operations, pd.DataFrame):
        return None

    if operations.empty:
        return None

    search_terms = [
        term.lower()
        for term in search_terms
    ]

    # Search row labels
    for row_label in operations.index:

        label = str(row_label).lower()

        if not any(
            term in label
            for term in search_terms
        ):
            continue

        try:
            row = operations.loc[row_label]
        except Exception:
            continue

        # Row may be Series
        if isinstance(row, pd.Series):

            for value in row.tolist():

                number = _safe_float(value)

                if number is not None:
                    return number

        else:

            number = _safe_float(row)

            if number is not None:
                return number

    return None


# ============================================================
# EXPENSE RATIO
# ============================================================

def _get_expense_ratio(
    info: dict,
    fund_operations: pd.DataFrame | None,
) -> float | None:
    """
    Attempt to obtain the ETF expense ratio.

    Returns a decimal value where possible.

    Example:
        0.0003 = 0.03%
    """

    # Try standard info fields first.

    possible_info_fields = [
        "annualReportExpenseRatio",
        "expenseRatio",
        "netExpenseRatio",
    ]

    for key in possible_info_fields:

        value = _safe_float(
            info.get(key)
        )

        if value is not None:
            return value

    # Try FundsData operations table.

    value = _find_operation_value(
        fund_operations,
        [
            "expense ratio",
            "annual report expense",
        ],
    )

    return value


# ============================================================
# ASSET CLASS
# ============================================================

def _determine_asset_class(
    asset_classes: dict,
    category: str,
) -> str:
    """
    Determine the dominant ETF asset class.

    Falls back to the ETF universe category.
    """

    if asset_classes:

        numeric_assets: dict[str, float] = {}

        for key, value in asset_classes.items():

            number = _safe_float(value)

            if number is not None:
                numeric_assets[str(key)] = number

        if numeric_assets:

            dominant = max(
                numeric_assets,
                key=numeric_assets.get,
            )

            # Clean common yfinance labels.
            mapping = {
                "stockPosition": "Equity",
                "bondPosition": "Fixed Income",
                "cashPosition": "Cash",
                "preferredPosition": "Preferred Stock",
                "convertiblePosition": "Convertible",
                "otherPosition": "Other",
            }

            return mapping.get(
                dominant,
                dominant,
            )

    # Category-based fallback.

    category_lower = category.lower()

    if "bond" in category_lower:
        return "Fixed Income"

    if category_lower in {
        "broad market",
        "growth",
        "value",
        "dividend",
        "technology",
        "financials",
        "healthcare",
        "energy",
        "real estate",
        "international",
    }:
        return "Equity"

    return "Other"


# ============================================================
# SINGLE ETF PROFILE
# ============================================================

def get_etf_data(
    ticker: str,
) -> dict:
    """
    Retrieve and normalize ETF data for one ticker.

    This is the primary function that scanner.py should call.
    """

    ticker = ticker.strip().upper()

    universe_record = get_etf(ticker) or {}

    universe_name = get_etf_name(ticker)
    category = get_etf_category(ticker)

    ticker_object = yf.Ticker(ticker)

    info = _get_info(
        ticker_object
    )

    fast_info = _get_fast_info(
        ticker_object
    )

    fund_data = _get_fund_data(
        ticker_object
    )

    operations = fund_data.get(
        "fund_operations"
    )

    # --------------------------------------------------------
    # FUND NAME
    # --------------------------------------------------------

    fund_name = _first_value(
        info.get("longName"),
        info.get("shortName"),
        universe_name,
        ticker,
    )

    # --------------------------------------------------------
    # ISSUER
    # --------------------------------------------------------

    overview = fund_data.get(
        "fund_overview",
        {},
    )

    issuer = _first_value(
        overview.get("family")
        if isinstance(overview, dict)
        else None,
        info.get("fundFamily"),
        info.get("companyOfficers"),
        "",
    )

    # companyOfficers isn't useful if returned as a list.
    if not isinstance(issuer, str):
        issuer = ""

    # --------------------------------------------------------
    # PRICES
    # --------------------------------------------------------

    price = _safe_float(
        _first_value(
            fast_info.get("last_price"),
            info.get("regularMarketPrice"),
            info.get("currentPrice"),
        )
    )

    nav = _safe_float(
        _first_value(
            info.get("navPrice"),
            info.get("nav"),
        )
    )

    fifty_two_week_high = _safe_float(
        _first_value(
            fast_info.get("year_high"),
            info.get("fiftyTwoWeekHigh"),
        )
    )

    fifty_two_week_low = _safe_float(
        _first_value(
            fast_info.get("year_low"),
            info.get("fiftyTwoWeekLow"),
        )
    )

    # --------------------------------------------------------
    # VOLUME
    # --------------------------------------------------------

    volume = _safe_int(
        _first_value(
            fast_info.get("last_volume"),
            info.get("volume"),
        )
    )

    average_volume = _safe_int(
        _first_value(
            fast_info.get(
                "three_month_average_volume"
            ),
            info.get("averageVolume"),
            info.get("averageDailyVolume3Month"),
        )
    )

    # --------------------------------------------------------
    # ASSETS
    # --------------------------------------------------------

    total_assets = _safe_float(
        _first_value(
            info.get("totalAssets"),
            info.get("netAssets"),
        )
    )

    # --------------------------------------------------------
    # YIELD
    # --------------------------------------------------------

    dividend_yield = _safe_float(
        _first_value(
            info.get("yield"),
            info.get("dividendYield"),
            info.get("trailingAnnualDividendYield"),
        )
    )

    # --------------------------------------------------------
    # EXPENSE RATIO
    # --------------------------------------------------------

    expense_ratio = _get_expense_ratio(
        info,
        operations,
    )

    # --------------------------------------------------------
    # ASSET CLASS
    # --------------------------------------------------------

    asset_class = _determine_asset_class(
        fund_data.get(
            "asset_classes",
            {},
        ),
        category,
    )

    # --------------------------------------------------------
    # RESULT
    # --------------------------------------------------------

    return {
        "ticker": ticker,

        "fund_name": _safe_string(
            fund_name,
            ticker,
        ),

        "category": category,

        "asset_class": asset_class,

        "issuer": _safe_string(
            issuer
        ),

        "expense_ratio": expense_ratio,

        "dividend_yield": dividend_yield,

        "total_assets": total_assets,

        "volume": volume,

        "average_volume": average_volume,

        "nav": nav,

        "price": price,

        "fifty_two_week_high": (
            fifty_two_week_high
        ),

        "fifty_two_week_low": (
            fifty_two_week_low
        ),

        "description": _safe_string(
            fund_data.get(
                "description"
            )
        ),

        "universe_name": _safe_string(
            universe_record.get(
                "name"
            )
        ),
    }


# ============================================================
# MULTIPLE ETFs
# ============================================================

def get_multiple_etf_data(
    tickers: list[str],
) -> pd.DataFrame:
    """
    Retrieve ETF information for multiple tickers.

    Failures for individual ETFs do not stop the entire batch.
    """

    records: list[dict] = []

    for ticker in tickers:

        try:

            record = get_etf_data(
                ticker
            )

            records.append(
                record
            )

        except Exception as exc:

            records.append(
                {
                    "ticker": (
                        ticker
                        .strip()
                        .upper()
                    ),
                    "error": str(exc),
                }
            )

    return pd.DataFrame(
        records
    )


# ============================================================
# VALIDATION
# ============================================================

def validate_etf_data(
    data: dict,
) -> dict:
    """
    Perform basic validation on a normalized ETF record.
    """

    ticker = _safe_string(
        data.get("ticker")
    )

    price = _safe_float(
        data.get("price")
    )

    return {
        "valid": bool(
            ticker
            and price is not None
            and price > 0
        ),
        "ticker": ticker,
        "has_name": bool(
            data.get("fund_name")
        ),
        "has_price": (
            price is not None
        ),
        "has_expense_ratio": (
            data.get("expense_ratio")
            is not None
        ),
        "has_assets": (
            data.get("total_assets")
            is not None
        ),
        "has_average_volume": (
            data.get("average_volume")
            is not None
        ),
    }


# ============================================================
# MODULE TEST
# ============================================================

if __name__ == "__main__":

    TEST_TICKERS = [
        "SPY",
        "QQQ",
        "SCHD",
        "BND",
    ]

    print()
    print("ETFTrends ETF Data Test")
    print("=" * 70)

    for symbol in TEST_TICKERS:

        print()
        print("-" * 70)
        print(symbol)
        print("-" * 70)

        try:

            data = get_etf_data(
                symbol
            )

            for key, value in data.items():

                if key == "description":
                    continue

                print(
                    f"{key:25} {value}"
                )

            print()
            print(
                "Validation:",
                validate_etf_data(
                    data
                ),
            )

        except Exception as exc:

            print(
                f"ERROR: {exc}"
            )