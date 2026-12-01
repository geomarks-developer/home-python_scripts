"""
ETFTrends - ETF Universe
========================

Loads and manages the ETF universe used by ETFTrends.

Architecture:

    data/etfs.csv
          |
          v
    core/universe.py
          |
          +--> scanner.py
          +--> screener
          +--> markets
          +--> ETF category filters

The universe module does NOT:
- call yfinance
- download prices
- calculate technical indicators
- calculate ETF scores
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


# ============================================================
# PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

ETF_UNIVERSE_FILE = DATA_DIR / "etfs.csv"


# ============================================================
# REQUIRED COLUMNS
# ============================================================

REQUIRED_COLUMNS = [
    "ticker",
    "name",
    "category",
]


# ============================================================
# DEFAULT ETF UNIVERSE
# ============================================================
#
# Used only if data/etfs.csv does not exist or cannot be loaded.
#
# Keeping a fallback universe allows ETFTrends to start even
# before the CSV has been populated.
# ============================================================

DEFAULT_ETFS = [
    {
        "ticker": "SPY",
        "name": "SPDR S&P 500 ETF Trust",
        "category": "Broad Market",
    },
    {
        "ticker": "VOO",
        "name": "Vanguard S&P 500 ETF",
        "category": "Broad Market",
    },
    {
        "ticker": "IVV",
        "name": "iShares Core S&P 500 ETF",
        "category": "Broad Market",
    },
    {
        "ticker": "VTI",
        "name": "Vanguard Total Stock Market ETF",
        "category": "Broad Market",
    },
    {
        "ticker": "QQQ",
        "name": "Invesco QQQ Trust",
        "category": "Growth",
    },
    {
        "ticker": "VUG",
        "name": "Vanguard Growth ETF",
        "category": "Growth",
    },
    {
        "ticker": "VTV",
        "name": "Vanguard Value ETF",
        "category": "Value",
    },
    {
        "ticker": "SCHD",
        "name": "Schwab U.S. Dividend Equity ETF",
        "category": "Dividend",
    },
    {
        "ticker": "VIG",
        "name": "Vanguard Dividend Appreciation ETF",
        "category": "Dividend",
    },
    {
        "ticker": "XLK",
        "name": "Technology Select Sector SPDR Fund",
        "category": "Technology",
    },
    {
        "ticker": "XLF",
        "name": "Financial Select Sector SPDR Fund",
        "category": "Financials",
    },
    {
        "ticker": "XLV",
        "name": "Health Care Select Sector SPDR Fund",
        "category": "Healthcare",
    },
    {
        "ticker": "XLE",
        "name": "Energy Select Sector SPDR Fund",
        "category": "Energy",
    },
    {
        "ticker": "VNQ",
        "name": "Vanguard Real Estate ETF",
        "category": "Real Estate",
    },
    {
        "ticker": "BND",
        "name": "Vanguard Total Bond Market ETF",
        "category": "Bonds",
    },
    {
        "ticker": "VXUS",
        "name": "Vanguard Total International Stock ETF",
        "category": "International",
    },
]


# ============================================================
# NORMALIZATION
# ============================================================

def normalize_universe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize an ETF universe DataFrame.

    Ensures:
    - required columns exist
    - tickers are uppercase
    - whitespace is removed
    - empty tickers are removed
    - duplicate tickers are removed
    - rows are sorted by ticker
    """

    if df is None or df.empty:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    df = df.copy()

    # Normalize column names
    df.columns = [
        str(column).strip().lower()
        for column in df.columns
    ]

    # Add any missing required columns
    for column in REQUIRED_COLUMNS:
        if column not in df.columns:
            df[column] = ""

    # Keep required columns first while preserving future
    # optional ETF fields.
    extra_columns = [
        column
        for column in df.columns
        if column not in REQUIRED_COLUMNS
    ]

    df = df[REQUIRED_COLUMNS + extra_columns]

    # Normalize ticker
    df["ticker"] = (
        df["ticker"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    # Normalize name
    df["name"] = (
        df["name"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    # Normalize category
    df["category"] = (
        df["category"]
        .fillna("Other")
        .astype(str)
        .str.strip()
    )

    df.loc[df["category"] == "", "category"] = "Other"

    # Remove blank tickers
    df = df[
        df["ticker"] != ""
    ].copy()

    # Remove duplicates
    df = df.drop_duplicates(
        subset=["ticker"],
        keep="first",
    )

    # Sort
    df = df.sort_values(
        by="ticker",
        ascending=True,
    )

    return df.reset_index(drop=True)


# ============================================================
# FALLBACK UNIVERSE
# ============================================================

def get_default_universe() -> pd.DataFrame:
    """
    Return the built-in fallback ETF universe.
    """

    return normalize_universe(
        pd.DataFrame(DEFAULT_ETFS)
    )


# ============================================================
# LOAD ETF UNIVERSE
# ============================================================

def load_etf_universe() -> pd.DataFrame:
    """
    Load the ETF universe from data/etfs.csv.

    Falls back to the built-in universe if the CSV:
    - does not exist
    - cannot be read
    - contains no usable ETF tickers
    """

    if not ETF_UNIVERSE_FILE.exists():
        return get_default_universe()

    try:
        df = pd.read_csv(ETF_UNIVERSE_FILE)
    except Exception:
        return get_default_universe()

    df = normalize_universe(df)

    if df.empty:
        return get_default_universe()

    return df


# ============================================================
# TICKER LIST
# ============================================================

def get_etf_tickers() -> list[str]:
    """
    Return all ETF symbols in the universe.

    Example:

        ["BND", "IVV", "QQQ", "SCHD", "SPY"]
    """

    df = load_etf_universe()

    if df.empty:
        return []

    return (
        df["ticker"]
        .dropna()
        .astype(str)
        .tolist()
    )


# ============================================================
# CATEGORY LIST
# ============================================================

def get_categories() -> list[str]:
    """
    Return the available ETF categories.
    """

    df = load_etf_universe()

    if df.empty:
        return []

    categories = (
        df["category"]
        .dropna()
        .astype(str)
        .str.strip()
    )

    categories = categories[
        categories != ""
    ]

    return sorted(
        categories.unique().tolist()
    )


# ============================================================
# FILTER BY CATEGORY
# ============================================================

def get_etfs_by_category(
    category: str,
) -> pd.DataFrame:
    """
    Return ETFs belonging to a particular category.

    The special category 'All' returns the complete universe.
    """

    df = load_etf_universe()

    if df.empty:
        return df

    if not category:
        return df

    if category.strip().lower() == "all":
        return df

    mask = (
        df["category"]
        .astype(str)
        .str.casefold()
        == category.strip().casefold()
    )

    return (
        df.loc[mask]
        .copy()
        .reset_index(drop=True)
    )


# ============================================================
# LOOK UP ETF
# ============================================================

def get_etf(
    ticker: str,
) -> dict | None:
    """
    Return the universe record for one ETF.

    Returns None when the ticker is not found.
    """

    if not ticker:
        return None

    ticker = ticker.strip().upper()

    df = load_etf_universe()

    if df.empty:
        return None

    match = df[
        df["ticker"] == ticker
    ]

    if match.empty:
        return None

    return match.iloc[0].to_dict()


# ============================================================
# ETF NAME
# ============================================================

def get_etf_name(
    ticker: str,
) -> str:
    """
    Return the ETF name.

    Falls back to the ticker if no name is available.
    """

    record = get_etf(ticker)

    if not record:
        return ticker.upper()

    name = str(
        record.get("name", "")
    ).strip()

    return name or ticker.upper()


# ============================================================
# ETF CATEGORY
# ============================================================

def get_etf_category(
    ticker: str,
) -> str:
    """
    Return the category for an ETF.
    """

    record = get_etf(ticker)

    if not record:
        return "Other"

    category = str(
        record.get("category", "")
    ).strip()

    return category or "Other"


# ============================================================
# UNIVERSE SUMMARY
# ============================================================

def get_universe_summary() -> pd.DataFrame:
    """
    Return the number of ETFs in each category.

    Useful for the Markets or Summary page.
    """

    df = load_etf_universe()

    if df.empty:
        return pd.DataFrame([
                "category",
                "etf_count",
            ]
        )

    summary = (
        df.groupby(
            "category",
            dropna=False,
        )
        .size()
        .reset_index(
            name="etf_count"
        )
        .sort_values(
            by=[
                "etf_count",
                "category",
            ],
            ascending=[
                False,
                True,
            ],
        )
    )

    return summary.reset_index(drop=True)


# ============================================================
# VALIDATION
# ============================================================

def validate_universe() -> dict:
    """
    Validate the currently configured ETF universe.

    Returns a simple diagnostic dictionary that can later be
    displayed in Streamlit or used by the scanner.
    """

    df = load_etf_universe()

    duplicate_count = int(
        df["ticker"].duplicated().sum()
    )

    blank_ticker_count = int(
        (df["ticker"].astype(str).str.strip() == "").sum()
    )

    return {
        "valid": (
            not df.empty
            and duplicate_count == 0
            and blank_ticker_count == 0
        ),
        "etf_count": len(df),
        "category_count": df["category"].nunique(),
        "duplicate_count": duplicate_count,
        "blank_ticker_count": blank_ticker_count,
        "source": str(ETF_UNIVERSE_FILE),
    }


# ============================================================
# MODULE TEST
# ============================================================

if __name__ == "__main__":

    universe = load_etf_universe()

    print()
    print("ETFTrends ETF Universe")
    print("=" * 60)
    print()

    print(universe.to_string(index=False))

    print()
    print(f"ETFs:       {len(universe)}")
    print(f"Categories: {len(get_categories())}")

    print()
    print("Categories:")
    for category in get_categories():
        print(f"  - {category}")

    print()
    print("Validation:")
    print(validate_universe())