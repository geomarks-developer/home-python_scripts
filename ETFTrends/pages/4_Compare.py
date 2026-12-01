"""
ETFTrends - Compare
===================

Side-by-side comparison of ETFs already stored in ETFTrends.

Architecture:

    Compare page
        ↓
    SQLite

This page does NOT:
- call yfinance
- refresh market data
- calculate scores
- calculate technical indicators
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
    page_title="Compare | ETFTrends",
    page_icon="⚖️",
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

    .compare-card {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 12px;
        padding: 0.85rem 1rem;
        min-height: 145px;
        margin-bottom: 0.75rem;
    }

    .compare-ticker {
        font-size: 1.25rem;
        font-weight: 700;
    }

    .compare-name {
        font-size: 0.83rem;
        opacity: 0.8;
        margin-top: 0.25rem;
        min-height: 42px;
    }

    .compare-trend {
        margin-top: 0.5rem;
        font-size: 0.88rem;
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
# DATA
# ============================================================

@st.cache_data(ttl=300)
def load_compare_data() -> pd.DataFrame:

    rows = get_all_etf_states()

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows)


# ============================================================
# FORMAT HELPERS
# ============================================================

def safe_float(
    value,
) -> float | None:

    try:
        value = float(value)
    except (TypeError, ValueError):
        return None

    if pd.isna(value):
        return None

    return value


def money(
    value,
) -> str:

    value = safe_float(value)

    if value is None:
        return "—"

    return f"${value:,.2f}"


def score(
    value,
) -> str:

    value = safe_float(value)

    if value is None:
        return "—"

    return f"{value:.1f}"


def percent(
    value,
    decimals: int = 1,
) -> str:
    """
    Format decimal value as percentage.

    Example:
        0.052 -> 5.2%
    """

    value = safe_float(value)

    if value is None:
        return "—"

    return (
        f"{value * 100:.{decimals}f}%"
    )


def expense_ratio(
    value,
) -> str:
    """
    Expense ratio is stored in percentage points.

    Example:
        0.06 -> 0.06%
    """

    value = safe_float(value)

    if value is None:
        return "—"

    return f"{value:.2f}%"


def large_money(
    value,
) -> str:

    value = safe_float(value)

    if value is None:
        return "—"

    if value >= 1_000_000_000_000:
        return (
            f"${value / 1_000_000_000_000:.2f}T"
        )

    if value >= 1_000_000_000:
        return (
            f"${value / 1_000_000_000:.1f}B"
        )

    if value >= 1_000_000:
        return (
            f"${value / 1_000_000:.1f}M"
        )

    return f"${value:,.0f}"


def volume(
    value,
) -> str:

    value = safe_float(value)

    if value is None:
        return "—"

    if value >= 1_000_000:
        return (
            f"{value / 1_000_000:.1f}M"
        )

    if value >= 1_000:
        return (
            f"{value / 1_000:.1f}K"
        )

    return f"{value:,.0f}"


def trend_display(
    value,
) -> str:

    trend = str(
        value or "Unknown"
    )

    return (
        f"{TREND_ICONS.get(trend, '⚪')} "
        f"{trend}"
    )


# ============================================================
# HEADER
# ============================================================

header_col, home_col = (
    st.columns([5, 1])
)

with header_col:

    st.title(
        "⚖️ ETF Compare"
    )

    st.caption(
        "Compare ETFTrends scores, performance, "
        "cost, yield, and technicals side by side."
    )


with home_col:

    st.write("")

    if st.button(
        "🏠 Home",
        use_container_width=True,
    ):

        st.switch_page(
            "pages/0_Summary.py"
        )


# ============================================================
# LOAD ETF DATA
# ============================================================

df = load_compare_data()

if df.empty:

    st.warning(
        "No ETFTrends data is available."
    )

    st.stop()


df["ticker"] = (
    df["ticker"]
    .astype(str)
    .str.upper()
)


ticker_options = sorted(
    df["ticker"]
    .dropna()
    .unique()
    .tolist()
)


# ============================================================
# DEFAULT ETF SELECTION
# ============================================================

default_tickers = [
    ticker
    for ticker in [
        "SPY",
        "QQQ",
        "SCHD",
    ]
    if ticker in ticker_options
]


if len(default_tickers) < 2:

    default_tickers = (
        ticker_options[:3]
    )


# ============================================================
# SELECT ETFs
# ============================================================

st.subheader(
    "Choose ETFs"
)


selected_tickers = st.multiselect(
    "Select 2 to 4 ETFs",
    options=ticker_options,
    default=default_tickers,
    max_selections=4,
)


if len(selected_tickers) < 2:

    st.info(
        "Select at least two ETFs to compare."
    )

    st.stop()


# ============================================================
# SELECT RECORDS
# ============================================================

selected_df = (
    df[
        df["ticker"].isin(
            selected_tickers
        )
    ]
    .copy()
)


# Preserve multiselect order.
selected_df["_order"] = (
    selected_df["ticker"]
    .map(
        {
            ticker: index
            for index, ticker
            in enumerate(
                selected_tickers
            )
        }
    )
)


selected_df = (
    selected_df.sort_values(
        "_order"
    )
)


records = [
    row.to_dict()
    for _, row
    in selected_df.iterrows()
]


# ============================================================
# ETF CARDS
# ============================================================

st.subheader(
    "Overview"
)


columns = st.columns(
    len(records)
)


for column, etf in zip(
    columns,
    records,
):

    ticker = etf.get(
        "ticker",
        "",
    )

    fund_name = (
        etf.get(
            "fund_name"
        )
        or ticker
    )

    category = (
        etf.get(
            "category"
        )
        or "—"
    )

    trend = (
        etf.get(
            "trend_state"
        )
        or "Unknown"
    )

    with column:

        card_html = (
            '<div class="compare-card">'
            f'<div class="compare-ticker">{ticker}</div>'
            f'<div class="compare-name">{fund_name}</div>'
            f'<div class="compare-trend">{trend_display(trend)}</div>'
            f'<div>{category}</div>'
            '</div>'
        )

        st.markdown(
            card_html,
            unsafe_allow_html=True,
        )

        st.metric(
            "ETFTrends Score",
            score(
                etf.get(
                    "total_score"
                )
            ),
        )

        if st.button(
            "View Details",
            key=(
                f"details_{ticker}"
            ),
            use_container_width=True,
        ):

            st.session_state[
                "selected_etf"
            ] = ticker

            st.switch_page(
                "pages/5_Details.py"
            )


# ============================================================
# SCORE COMPARISON
# ============================================================

st.subheader(
    "🎯 Scores"
)


score_rows = [
    (
        "Overall",
        "total_score",
        100,
    ),
    (
        "Trend",
        "trend_score",
        35,
    ),
    (
        "Momentum",
        "momentum_score",
        25,
    ),
    (
        "Performance",
        "performance_score",
        20,
    ),
    (
        "ETF Quality",
        "quality_score",
        20,
    ),
]


for label, field, maximum in (
    score_rows
):

    st.markdown(
        f"**{label}**"
    )

    metric_columns = (
        st.columns(
            len(records)
        )
    )

    for column, etf in zip(
        metric_columns,
        records,
    ):

        value = safe_float(
            etf.get(field)
        )

        with column:

            st.metric(
                etf["ticker"],
                (
                    f"{value:.1f} / {maximum}"
                    if value is not None
                    else "—"
                ),
            )


# ============================================================
# PERFORMANCE
# ============================================================

st.subheader(
    "📈 Performance"
)


performance_fields = [
    ("1 Month", "return_1m"),
    ("3 Months", "return_3m"),
    ("6 Months", "return_6m"),
    ("1 Year", "return_1y"),
]


for label, field in (
    performance_fields
):

    metric_columns = (
        st.columns(
            len(records)
        )
    )

    for column, etf in zip(
        metric_columns,
        records,
    ):

        with column:

            st.metric(
                f"{etf['ticker']} • {label}",
                percent(
                    etf.get(field)
                ),
            )


# ============================================================
# ETF CHARACTERISTICS
# ============================================================

st.subheader(
    "🏦 Fund Characteristics"
)


fund_fields = [
    (
        "Expense Ratio",
        "expense_ratio",
        expense_ratio,
    ),
    (
        "Yield",
        "dividend_yield",
        lambda value:
            percent(
                value,
                decimals=2,
            ),
    ),
    (
        "Assets",
        "total_assets",
        large_money,
    ),
    (
        "Average Volume",
        "average_volume",
        volume,
    ),
    (
        "NAV",
        "nav",
        money,
    ),
]


for label, field, formatter in (
    fund_fields
):

    metric_columns = (
        st.columns(
            len(records)
        )
    )

    for column, etf in zip(
        metric_columns,
        records,
    ):

        with column:

            st.metric(
                f"{etf['ticker']} • {label}",
                formatter(
                    etf.get(field)
                ),
            )


# ============================================================
# TECHNICALS
# ============================================================

st.subheader(
    "📊 Technicals"
)


technical_fields = [
    (
        "Price",
        "price",
        money,
    ),
    (
        "50-Day Average",
        "sma_50",
        money,
    ),
    (
        "200-Day Average",
        "sma_200",
        money,
    ),
    (
        "RSI",
        "rsi",
        lambda value:
            (
                f"{safe_float(value):.1f}"
                if safe_float(value)
                is not None
                else "—"
            ),
    ),
    (
        "MACD",
        "macd",
        lambda value:
            (
                f"{safe_float(value):.2f}"
                if safe_float(value)
                is not None
                else "—"
            ),
    ),
]


for label, field, formatter in (
    technical_fields
):

    metric_columns = (
        st.columns(
            len(records)
        )
    )

    for column, etf in zip(
        metric_columns,
        records,
    ):

        with column:

            st.metric(
                f"{etf['ticker']} • {label}",
                formatter(
                    etf.get(field)
                ),
            )


# ============================================================
# 52-WEEK POSITION
# ============================================================

st.subheader(
    "52-Week Position"
)


range_columns = st.columns(
    len(records)
)


for column, etf in zip(
    range_columns,
    records,
):

    with column:

        ticker = etf.get(
            "ticker",
            "",
        )

        current = safe_float(
            etf.get(
                "price"
            )
        )

        low = safe_float(
            etf.get(
                "fifty_two_week_low"
            )
        )

        high = safe_float(
            etf.get(
                "fifty_two_week_high"
            )
        )

        st.markdown(
            f"**{ticker}**"
        )

        st.caption(
            f"{money(low)} → {money(high)}"
        )

        if (
            current is not None
            and low is not None
            and high is not None
            and high > low
        ):

            position = (
                (
                    current - low
                )
                / (
                    high - low
                )
            )

            position = min(
                max(
                    position,
                    0.0,
                ),
                1.0,
            )

            st.progress(
                position
            )

            st.caption(
                f"Current: {money(current)}"
            )

        else:

            st.write("—")


# ============================================================
# COMPARISON TABLE
# ============================================================

st.subheader(
    "Comparison Table"
)


comparison_rows = []


def add_compare_row(
    metric: str,
    field: str,
    formatter,
) -> None:

    row = {
        "Metric": metric
    }

    for etf in records:

        row[
            etf["ticker"]
        ] = formatter(
            etf.get(field)
        )

    comparison_rows.append(
        row
    )


add_compare_row(
    "Trend",
    "trend_state",
    trend_display,
)

add_compare_row(
    "Score",
    "total_score",
    score,
)

add_compare_row(
    "Price",
    "price",
    money,
)

add_compare_row(
    "1 Month",
    "return_1m",
    percent,
)

add_compare_row(
    "3 Months",
    "return_3m",
    percent,
)

add_compare_row(
    "6 Months",
    "return_6m",
    percent,
)

add_compare_row(
    "1 Year",
    "return_1y",
    percent,
)

add_compare_row(
    "Expense Ratio",
    "expense_ratio",
    expense_ratio,
)

add_compare_row(
    "Yield",
    "dividend_yield",
    lambda value:
        percent(
            value,
            decimals=2,
        ),
)

add_compare_row(
    "Assets",
    "total_assets",
    large_money,
)

add_compare_row(
    "Average Volume",
    "average_volume",
    volume,
)

add_compare_row(
    "50-Day Average",
    "sma_50",
    money,
)

add_compare_row(
    "200-Day Average",
    "sma_200",
    money,
)


comparison_df = pd.DataFrame(
    comparison_rows
)


st.dataframe(
    comparison_df,
    hide_index=True,
    width="stretch",
)


# ============================================================
# FOOTER
# ============================================================

st.divider()

st.caption(
    "Comparisons use the latest ETFTrends scan stored in "
    "SQLite. Refresh market data from Home when updated "
    "scores are needed."
)
