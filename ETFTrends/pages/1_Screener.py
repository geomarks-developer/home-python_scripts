"""
ETFTrends Screener
==================

Mobile-friendly ETF screener.

Architecture rule:

    Streamlit page
        ↓
    SQLite

This page does NOT:
- call yfinance
- calculate technical indicators
- calculate ETF scores
- scan the ETF universe

Market-data refreshes are handled from the ETFTrends home page.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.database import (
    get_all_etf_states,
    initialize_database,
)


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="Screener | ETFTrends",
    page_icon="🔎",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ============================================================
# DATABASE
# ============================================================

initialize_database()


# ============================================================
# CONSTANTS
# ============================================================

TREND_ORDER = [
    "Strong Bullish",
    "Bullish",
    "Accumulation",
    "Extended",
    "Weakening",
    "Bearish",
]

TREND_ICONS = {
    "Strong Bullish": "🟢",
    "Bullish": "🟢",
    "Accumulation": "🔵",
    "Extended": "🟡",
    "Weakening": "🟠",
    "Bearish": "🔴",
    "Unknown": "⚪",
}


# ============================================================
# CSS
# ============================================================

st.markdown(
    """
    <style>

    .block-container {
        padding-top: 2.5rem;
        padding-bottom: 3rem;
        max-width: 1200px;
    }

    h1 {
        margin-bottom: 0.15rem;
    }

    div[data-testid="stMetric"] {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 10px;
        padding: 0.5rem 0.75rem;
    }

    @media (max-width: 640px) {

        .block-container {
            padding-left: 0.75rem;
            padding-right: 0.75rem;
        }

    }

    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# LOAD SQLITE DATA
# ============================================================

@st.cache_data(ttl=300)
def load_screener_data() -> pd.DataFrame:
    """
    Load ETFTrends results from SQLite.
    """

    rows = get_all_etf_states()

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows)


# ============================================================
# DISPLAY HELPERS
# ============================================================

def trend_display(
    value: str | None,
) -> str:
    """
    Return trend icon + label.
    """

    trend = (
        str(value)
        if value
        else "Unknown"
    )

    icon = TREND_ICONS.get(
        trend,
        "⚪",
    )

    return f"{icon} {trend}"


def format_percent(
    value,
    decimals: int = 1,
) -> str:
    """
    Convert decimal value to percentage.

    Example:

        0.052 -> 5.2%
    """

    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"

    if pd.isna(number):
        return "—"

    return f"{number * 100:.{decimals}f}%"


def format_expense_ratio(
    value,
) -> str:
    """
    Expense ratio is already stored in percentage points.

    Example:

        0.06 -> 0.06%
    """

    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"

    if pd.isna(number):
        return "—"

    return f"{number:.2f}%"


def format_price(
    value,
) -> str:
    """
    Format ETF price.
    """

    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"

    if pd.isna(number):
        return "—"

    return f"${number:,.2f}"


# ============================================================
# HEADER
# ============================================================

header_col, home_col = st.columns(
    [5, 1]
)

with header_col:

    st.title("🔎 ETF Screener")

    st.caption(
        "Find ETFs by category, trend, score, "
        "performance, cost, and yield."
    )

with home_col:

    st.write("")

    if st.button(
        "🏠 Home",
        use_container_width=True,
    ):
        st.switch_page("pages/0_Summary.py")


# ============================================================
# LOAD DATA
# ============================================================

df = load_screener_data()


if df.empty:

    st.warning(
        "No ETF scan data is currently available."
    )

    st.info(
        "Return to ETFTrends and run "
        "**Refresh Market Data**."
    )

    st.stop()


# ============================================================
# NORMALIZE DATA
# ============================================================

numeric_columns = [
    "price",
    "total_score",
    "return_1m",
    "return_3m",
    "return_6m",
    "return_1y",
    "expense_ratio",
    "dividend_yield",
    "total_assets",
    "average_volume",
]

for column in numeric_columns:

    if column in df.columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )


# ============================================================
# FILTERS
# ============================================================

st.subheader("Filters")


# ------------------------------------------------------------
# SEARCH
# ------------------------------------------------------------

search = st.text_input(
    "Search",
    placeholder="Ticker or ETF name",
)


# ------------------------------------------------------------
# CATEGORY
# ------------------------------------------------------------

categories = sorted(
    df["category"]
    .dropna()
    .astype(str)
    .unique()
    .tolist()
)

category = st.selectbox(
    "Category",
    options=[
        "All",
        *categories,
    ],
)


# ------------------------------------------------------------
# TREND
# ------------------------------------------------------------

available_trends = [
    trend
    for trend in TREND_ORDER
    if trend
    in df["trend_state"]
    .dropna()
    .unique()
]

trend = st.selectbox(
    "Trend",
    options=[
        "All",
        *available_trends,
    ],
)


# ------------------------------------------------------------
# SCORE
# ------------------------------------------------------------

score_min = int(
    df["total_score"]
    .dropna()
    .min()
)

score_max = int(
    df["total_score"]
    .dropna()
    .max()
)

minimum_score = st.slider(
    "Minimum ETF Score",
    min_value=0,
    max_value=100,
    value=max(
        0,
        score_min,
    ),
)


# ------------------------------------------------------------
# SORT
# ------------------------------------------------------------

sort_option = st.selectbox(
    "Sort By",
    options=[
        "Score: High to Low",
        "Score: Low to High",
        "1 Month: High to Low",
        "6 Month: High to Low",
        "1 Year: High to Low",
        "Expense Ratio: Low to High",
        "Dividend Yield: High to Low",
        "Ticker",
    ],
)


# ============================================================
# APPLY FILTERS
# ============================================================

filtered = df.copy()


# ------------------------------------------------------------
# SEARCH FILTER
# ------------------------------------------------------------

if search.strip():

    search_value = (
        search.strip().casefold()
    )

    ticker_match = (
        filtered["ticker"]
        .fillna("")
        .astype(str)
        .str.casefold()
        .str.contains(
            search_value,
            regex=False,
        )
    )

    name_match = (
        filtered["fund_name"]
        .fillna("")
        .astype(str)
        .str.casefold()
        .str.contains(
            search_value,
            regex=False,
        )
    )

    filtered = filtered[
        ticker_match
        | name_match
    ]


# ------------------------------------------------------------
# CATEGORY FILTER
# ------------------------------------------------------------

if category != "All":

    filtered = filtered[
        filtered["category"]
        == category
    ]


# ------------------------------------------------------------
# TREND FILTER
# ------------------------------------------------------------

if trend != "All":

    filtered = filtered[
        filtered["trend_state"]
        == trend
    ]


# ------------------------------------------------------------
# SCORE FILTER
# ------------------------------------------------------------

filtered = filtered[
    filtered["total_score"]
    >= minimum_score
]


# ============================================================
# SORT
# ============================================================

sort_map = {
    "Score: High to Low":
        ("total_score", False),

    "Score: Low to High":
        ("total_score", True),

    "1 Month: High to Low":
        ("return_1m", False),

    "6 Month: High to Low":
        ("return_6m", False),

    "1 Year: High to Low":
        ("return_1y", False),

    "Expense Ratio: Low to High":
        ("expense_ratio", True),

    "Dividend Yield: High to Low":
        ("dividend_yield", False),

    "Ticker":
        ("ticker", True),
}

sort_column, ascending = sort_map[
    sort_option
]

filtered = filtered.sort_values(
    by=sort_column,
    ascending=ascending,
    na_position="last",
)


# ============================================================
# RESULTS SUMMARY
# ============================================================

st.divider()

metric1, metric2, metric3 = st.columns(
    3
)

with metric1:

    st.metric(
        "Results",
        len(filtered),
    )

with metric2:

    if not filtered.empty:

        avg_score = (
            filtered["total_score"]
            .mean()
        )

        st.metric(
            "Average Score",
            f"{avg_score:.1f}",
        )

    else:

        st.metric(
            "Average Score",
            "—",
        )

with metric3:

    if not filtered.empty:

        strong_count = int(
            (
                filtered["trend_state"]
                == "Strong Bullish"
            ).sum()
        )

        st.metric(
            "Strong Bullish",
            strong_count,
        )

    else:

        st.metric(
            "Strong Bullish",
            0,
        )


# ============================================================
# NO MATCHES
# ============================================================

if filtered.empty:

    st.info(
        "No ETFs match the current filters."
    )

    st.stop()


# ============================================================
# BUILD DISPLAY TABLE
# ============================================================

display = filtered[
    [
        "ticker",
        "fund_name",
        "category",
        "trend_state",
        "total_score",
        "price",
        "return_1m",
        "return_6m",
        "return_1y",
        "expense_ratio",
        "dividend_yield",
    ]
].copy()


display["trend_state"] = (
    display["trend_state"]
    .apply(
        trend_display
    )
)


display["total_score"] = (
    pd.to_numeric(
        display["total_score"],
        errors="coerce",
    )
    .round(1)
)


display["price"] = (
    display["price"]
    .apply(
        format_price
    )
)


display["return_1m"] = (
    display["return_1m"]
    .apply(
        format_percent
    )
)


display["return_6m"] = (
    display["return_6m"]
    .apply(
        format_percent
    )
)


display["return_1y"] = (
    display["return_1y"]
    .apply(
        format_percent
    )
)


display["expense_ratio"] = (
    display["expense_ratio"]
    .apply(
        format_expense_ratio
    )
)


display["dividend_yield"] = (
    display["dividend_yield"]
    .apply(
        format_percent
    )
)


display.rename(
    columns={
        "ticker": "Ticker",
        "fund_name": "ETF",
        "category": "Category",
        "trend_state": "Trend",
        "total_score": "Score",
        "price": "Price",
        "return_1m": "1M",
        "return_6m": "6M",
        "return_1y": "1Y",
        "expense_ratio": "Expense",
        "dividend_yield": "Yield",
    },
    inplace=True,
)


# ============================================================
# CLICKABLE RESULTS TABLE
# ============================================================

st.subheader("ETF Results")

st.caption(
    "Select an ETF row, then open its Details page."
)


# ------------------------------------------------------------
# NATIVE STREAMLIT SELECTABLE TABLE
# ------------------------------------------------------------

selection_event = st.dataframe(
    display,
    hide_index=True,
    width="stretch",
    height=min(
        620,
        38 + len(display) * 35,
    ),
    on_select="rerun",
    selection_mode="single-row",
    key="etf_screener_table",
    column_config={
        "Ticker": st.column_config.TextColumn(
            "Ticker",
            width="small",
        ),

        "ETF": st.column_config.TextColumn(
            "ETF",
            width="large",
        ),

        "Category": st.column_config.TextColumn(
            "Category",
            width="medium",
        ),

        "Trend": st.column_config.TextColumn(
            "Trend",
            width="medium",
        ),

        "Score": st.column_config.NumberColumn(
            "Score",
            format="%.1f",
            width="small",
        ),

        "Price": st.column_config.TextColumn(
            "Price",
            width="small",
        ),

        "1M": st.column_config.TextColumn(
            "1M",
            width="small",
        ),

        "6M": st.column_config.TextColumn(
            "6M",
            width="small",
        ),

        "1Y": st.column_config.TextColumn(
            "1Y",
            width="small",
        ),

        "Expense": st.column_config.TextColumn(
            "Expense",
            width="small",
        ),

        "Yield": st.column_config.TextColumn(
            "Yield",
            width="small",
        ),
    },
)


# ============================================================
# HANDLE SELECTED ROW
# ============================================================

selected_indexes = (
    selection_event.selection.rows
)

if selected_indexes:

    selected_index = (
        selected_indexes[0]
    )

    selected_ticker = str(
        display.iloc[
            selected_index
        ]["Ticker"]
    ).strip().upper()

    st.session_state[
        "selected_etf"
    ] = selected_ticker

    action_col1, action_col2 = (
        st.columns([3, 1])
    )

    with action_col1:

        st.success(
            f"{selected_ticker} selected."
        )

    with action_col2:

        if st.button(
            "Open Details",
            type="primary",
            use_container_width=True,
        ):

            st.switch_page(
                "pages/5_Details.py"
            )


