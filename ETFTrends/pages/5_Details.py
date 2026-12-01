"""
ETFTrends - ETF Details
=======================

Detailed view for one ETF.

Architecture rule:

    Screener
        ↓
    st.session_state["selected_etf"]
        ↓
    Details
        ↓
    SQLite

This page does NOT:
- call yfinance
- scan the ETF universe
- calculate scores
- calculate technical indicators
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.database import (
    get_etf_state,
    initialize_database,
)


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="ETF Details | ETFTrends",
    page_icon="📊",
    layout="centered",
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
        max-width: 900px;
    }

    h1 {
        margin-bottom: 0.15rem;
    }

    .trend-banner {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 12px;
        padding: 0.85rem 1rem;
        margin-top: 0.5rem;
        margin-bottom: 1rem;
    }

    .trend-title {
        font-size: 1.1rem;
        font-weight: 700;
    }

    .trend-subtitle {
        font-size: 0.85rem;
        opacity: 0.75;
        margin-top: 0.25rem;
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
# FORMAT HELPERS
# ============================================================

def safe_float(
    value,
) -> float | None:
    """
    Safely convert a value to float.
    """

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if pd.isna(number):
        return None

    return number


def format_score(
    value,
) -> str:

    number = safe_float(value)

    if number is None:
        return "—"

    return f"{number:.1f}"


def format_price(
    value,
) -> str:

    number = safe_float(value)

    if number is None:
        return "—"

    return f"${number:,.2f}"


def format_percent(
    value,
    decimals: int = 1,
) -> str:
    """
    Format decimal value as percentage.

    Example:
        0.052 -> 5.2%
    """

    number = safe_float(value)

    if number is None:
        return "—"

    return (
        f"{number * 100:.{decimals}f}%"
    )


def format_expense_ratio(
    value,
) -> str:
    """
    ETFTrends stores expense ratios in percentage points.

    Example:
        0.06 -> 0.06%
    """

    number = safe_float(value)

    if number is None:
        return "—"

    return f"{number:.2f}%"


def format_large_number(
    value,
) -> str:

    number = safe_float(value)

    if number is None:
        return "—"

    if number >= 1_000_000_000_000:

        return (
            f"${number / 1_000_000_000_000:.2f}T"
        )

    if number >= 1_000_000_000:

        return (
            f"${number / 1_000_000_000:.1f}B"
        )

    if number >= 1_000_000:

        return (
            f"${number / 1_000_000:.1f}M"
        )

    return f"${number:,.0f}"


def format_volume(
    value,
) -> str:

    number = safe_float(value)

    if number is None:
        return "—"

    if number >= 1_000_000:

        return (
            f"{number / 1_000_000:.1f}M"
        )

    if number >= 1_000:

        return (
            f"{number / 1_000:.1f}K"
        )

    return f"{number:,.0f}"


# ============================================================
# NAVIGATION
# ============================================================

nav1, nav2 = st.columns(2)

with nav1:

    if st.button(
        "← Screener",
        use_container_width=True,
    ):

        st.switch_page(
            "pages/1_Screener.py"
        )


with nav2:

    if st.button(
        "🏠 Home",
        use_container_width=True,
    ):

        st.switch_page(
            "pages/0_Summary.py"
        )


# ============================================================
# SELECTED ETF
# ============================================================

selected_ticker = st.session_state.get(
    "selected_etf"
)


# ============================================================
# ALLOW DIRECT ETF SELECTION
# ============================================================

if not selected_ticker:

    from core.database import get_all_etf_states

    available_etfs = get_all_etf_states()

    st.title("📊 ETF Details")

    if not available_etfs:

        st.warning(
            "No ETF data is available."
        )

        st.stop()

    ticker_options = [
        row["ticker"]
        for row in available_etfs
        if row.get("ticker")
    ]

    selected_ticker = st.selectbox(
        "Select an ETF",
        options=ticker_options,
        index=None,
        placeholder="Choose an ETF",
    )

    if not selected_ticker:

        st.info(
            "Choose an ETF above or select one "
            "from the Screener."
        )

        st.stop()

    st.session_state[
        "selected_etf"
    ] = selected_ticker


# ============================================================
# LOAD ETF
# ============================================================

etf = get_etf_state(
    selected_ticker
)


if not etf:

    st.error(
        f"No ETFTrends data was found for {selected_ticker}."
    )

    st.stop()


# ============================================================
# BASIC VALUES
# ============================================================

ticker = etf.get(
    "ticker",
    selected_ticker,
)

fund_name = (
    etf.get("fund_name")
    or ticker
)

category = (
    etf.get("category")
    or "—"
)

asset_class = (
    etf.get("asset_class")
    or "—"
)

issuer = (
    etf.get("issuer")
    or "—"
)

trend = (
    etf.get("trend_state")
    or "Unknown"
)

trend_icon = TREND_ICONS.get(
    trend,
    "⚪",
)

rating = (
    etf.get("score_rating")
    or "—"
)


# ============================================================
# HEADER
# ============================================================

st.title(
    f"{trend_icon} {ticker}"
)

st.subheader(
    fund_name
)

st.caption(
    f"{category} • {asset_class}"
)


# ============================================================
# TREND / SCORE BANNER
# ============================================================

banner_html = (
    '<div class="trend-banner">'
    f'<div class="trend-title">{trend_icon} {trend}</div>'
    f'<div class="trend-subtitle">'
    f'ETFTrends Score: {format_score(etf.get("total_score"))}'
    f' • {rating}'
    '</div>'
    '</div>'
)

st.markdown(
    banner_html,
    unsafe_allow_html=True,
)


# ============================================================
# PRIMARY METRICS
# ============================================================

metric1, metric2 = st.columns(2)

with metric1:

    st.metric(
        "Price",
        format_price(
            etf.get("price")
        ),
    )

    st.metric(
        "ETFTrends Score",
        format_score(
            etf.get("total_score")
        ),
    )


with metric2:

    st.metric(
        "NAV",
        format_price(
            etf.get("nav")
        ),
    )

    st.metric(
        "Yield",
        format_percent(
            etf.get(
                "dividend_yield"
            ),
            decimals=2,
        ),
    )


# ============================================================
# PERFORMANCE
# ============================================================

st.subheader(
    "📈 Performance"
)

perf1, perf2 = st.columns(2)

with perf1:

    st.metric(
        "1 Month",
        format_percent(
            etf.get("return_1m")
        ),
    )

    st.metric(
        "6 Months",
        format_percent(
            etf.get("return_6m")
        ),
    )


with perf2:

    st.metric(
        "3 Months",
        format_percent(
            etf.get("return_3m")
        ),
    )

    st.metric(
        "1 Year",
        format_percent(
            etf.get("return_1y")
        ),
    )


# ============================================================
# SCORE BREAKDOWN
# ============================================================

st.subheader(
    "🎯 Score Breakdown"
)

trend_score = safe_float(
    etf.get("trend_score")
) or 0.0

momentum_score = safe_float(
    etf.get("momentum_score")
) or 0.0

performance_score = safe_float(
    etf.get("performance_score")
) or 0.0

quality_score = safe_float(
    etf.get("quality_score")
) or 0.0


st.write(
    f"**Trend**  "
    f"{trend_score:.1f} / 35"
)

st.progress(
    min(
        max(
            trend_score / 35,
            0.0,
        ),
        1.0,
    )
)


st.write(
    f"**Momentum**  "
    f"{momentum_score:.1f} / 25"
)

st.progress(
    min(
        max(
            momentum_score / 25,
            0.0,
        ),
        1.0,
    )
)


st.write(
    f"**Performance**  "
    f"{performance_score:.1f} / 20"
)

st.progress(
    min(
        max(
            performance_score / 20,
            0.0,
        ),
        1.0,
    )
)


st.write(
    f"**ETF Quality**  "
    f"{quality_score:.1f} / 20"
)

st.progress(
    min(
        max(
            quality_score / 20,
            0.0,
        ),
        1.0,
    )
)


# ============================================================
# TECHNICALS
# ============================================================

st.subheader(
    "📊 Technicals"
)

tech1, tech2 = st.columns(2)

with tech1:

    st.metric(
        "50-Day Average",
        format_price(
            etf.get("sma_50")
        ),
    )

    rsi = safe_float(
        etf.get("rsi")
    )

    st.metric(
        "RSI",
        (
            f"{rsi:.1f}"
            if rsi is not None
            else "—"
        ),
    )


with tech2:

    st.metric(
        "200-Day Average",
        format_price(
            etf.get("sma_200")
        ),
    )

    macd = safe_float(
        etf.get("macd")
    )

    st.metric(
        "MACD",
        (
            f"{macd:.2f}"
            if macd is not None
            else "—"
        ),
    )


# ============================================================
# 52-WEEK RANGE
# ============================================================

st.subheader(
    "52-Week Range"
)

range_low = safe_float(
    etf.get(
        "fifty_two_week_low"
    )
)

range_high = safe_float(
    etf.get(
        "fifty_two_week_high"
    )
)

current_price = safe_float(
    etf.get("price")
)


range_col1, range_col2 = (
    st.columns(2)
)

with range_col1:

    st.metric(
        "52-Week Low",
        format_price(
            range_low
        ),
    )


with range_col2:

    st.metric(
        "52-Week High",
        format_price(
            range_high
        ),
    )


if (
    range_low is not None
    and range_high is not None
    and current_price is not None
    and range_high > range_low
):

    range_position = (
        (
            current_price
            - range_low
        )
        / (
            range_high
            - range_low
        )
    )

    range_position = min(
        max(
            range_position,
            0.0,
        ),
        1.0,
    )

    st.progress(
        range_position
    )

    st.caption(
        f"Current price: "
        f"{format_price(current_price)}"
    )


# ============================================================
# ETF PROFILE
# ============================================================

st.subheader(
    "🏦 ETF Profile"
)

profile1, profile2 = st.columns(2)

with profile1:

    st.metric(
        "Expense Ratio",
        format_expense_ratio(
            etf.get(
                "expense_ratio"
            )
        ),
    )

    st.metric(
        "Assets",
        format_large_number(
            etf.get(
                "total_assets"
            )
        ),
    )


with profile2:

    st.metric(
        "Avg Volume",
        format_volume(
            etf.get(
                "average_volume"
            )
        ),
    )

    st.metric(
        "Yield",
        format_percent(
            etf.get(
                "dividend_yield"
            ),
            decimals=2,
        ),
    )


# ============================================================
# FUND INFORMATION
# ============================================================

with st.expander(
    "Fund Information",
    expanded=False,
):

    st.write(
        f"**Ticker:** {ticker}"
    )

    st.write(
        f"**Fund:** {fund_name}"
    )

    st.write(
        f"**Issuer:** {issuer}"
    )

    st.write(
        f"**Category:** {category}"
    )

    st.write(
        f"**Asset Class:** {asset_class}"
    )

    st.write(
        f"**Score Rating:** {rating}"
    )

    last_updated = (
        etf.get("last_updated")
        or "—"
    )

    st.write(
        f"**Last Updated:** "
        f"{last_updated}"
    )


# ============================================================
# FOOTER NAVIGATION
# ============================================================

st.divider()

bottom1, bottom2 = st.columns(2)

with bottom1:

    if st.button(
        "← Back to Screener",
        key="bottom_screener",
        use_container_width=True,
    ):

        st.switch_page(
            "pages/1_Screener.py"
        )


with bottom2:

    if st.button(
        "🏠 ETFTrends",
        key="bottom_home",
        use_container_width=True,
    ):

        st.switch_page(
            "pages/0_Summary.py"
        )
