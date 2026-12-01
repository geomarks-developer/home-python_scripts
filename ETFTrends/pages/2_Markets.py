"""
ETFTrends - Markets
===================

Category-level ETF market dashboard.

This page reads the latest ETFTrends scan from SQLite.

It does NOT:
- call yfinance
- refresh market data
- recalculate technicals
- recalculate ETF scores
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.database import (
    get_all_etf_states,
    get_latest_data_timestamp,
    initialize_database,
)


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="Markets | ETFTrends",
    page_icon="🌎",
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


TREND_VALUES = {
    "Strong Bullish": 3,
    "Bullish": 2,
    "Accumulation": 1,
    "Extended": 1,
    "Weakening": -1,
    "Bearish": -2,
    "Unknown": 0,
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

    .market-card {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 12px;
        padding: 0.85rem 1rem;
        margin-bottom: 0.7rem;
    }

    .market-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 1rem;
    }

    .market-category {
        font-size: 1.05rem;
        font-weight: 700;
    }

    .market-score {
        font-size: 1.05rem;
        font-weight: 700;
    }

    .market-details {
        margin-top: 0.4rem;
        font-size: 0.85rem;
        opacity: 0.85;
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
def load_market_data() -> pd.DataFrame:
    """
    Load ETFTrends states from SQLite.
    """

    rows = get_all_etf_states()

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows)


# ============================================================
# HELPERS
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


def percent(
    value,
    decimals: int = 1,
) -> str:

    value = safe_float(value)

    if value is None:
        return "—"

    return (
        f"{value * 100:.{decimals}f}%"
    )


def score(
    value,
) -> str:

    value = safe_float(value)

    if value is None:
        return "—"

    return f"{value:.1f}"


def market_icon(
    value,
) -> str:
    """
    Translate category trend strength into a simple icon.
    """

    value = safe_float(value)

    if value is None:
        return "⚪"

    if value >= 2:
        return "🟢"

    if value >= 0.5:
        return "🔵"

    if value > -1:
        return "🟡"

    if value > -2:
        return "🟠"

    return "🔴"


def market_label(
    value,
) -> str:

    value = safe_float(value)

    if value is None:
        return "Unknown"

    if value >= 2:
        return "Strong"

    if value >= 0.5:
        return "Positive"

    if value > -1:
        return "Mixed"

    if value > -2:
        return "Weakening"

    return "Bearish"


# ============================================================
# HEADER
# ============================================================

header_col, home_col = (
    st.columns([5, 1])
)

with header_col:

    st.title("🌎 ETF Markets")

    st.caption(
        "See where ETFTrends is finding strength "
        "and weakness across ETF categories."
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
# LOAD DATA
# ============================================================

df = load_market_data()

if df.empty:

    st.warning(
        "No ETFTrends market data is available."
    )

    st.stop()


# ============================================================
# NORMALIZE
# ============================================================

numeric_columns = [
    "total_score",
    "return_1m",
    "return_3m",
    "return_6m",
    "return_1y",
]

for column in numeric_columns:

    if column in df.columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )


df["trend_state"] = (
    df["trend_state"]
    .fillna("Unknown")
)


df["trend_value"] = (
    df["trend_state"]
    .map(TREND_VALUES)
    .fillna(0)
)


# ============================================================
# MARKET SUMMARY
# ============================================================

st.subheader(
    "Market Snapshot"
)


strong_count = int(
    (
        df["trend_state"]
        == "Strong Bullish"
    ).sum()
)


weakening_count = int(
    (
        df["trend_state"]
        == "Weakening"
    ).sum()
)


bearish_count = int(
    (
        df["trend_state"]
        == "Bearish"
    ).sum()
)


metric1, metric2, metric3, metric4 = (
    st.columns(4)
)


with metric1:

    st.metric(
        "ETFs",
        len(df),
    )


with metric2:

    st.metric(
        "Strong Bullish",
        strong_count,
    )


with metric3:

    st.metric(
        "Weakening",
        weakening_count,
    )


with metric4:

    st.metric(
        "Bearish",
        bearish_count,
    )


# ============================================================
# CATEGORY AGGREGATION
# ============================================================

category_summary = (
    df.groupby(
        "category",
        dropna=False,
    )
    .agg(
        etfs=(
            "ticker",
            "count",
        ),
        average_score=(
            "total_score",
            "mean",
        ),
        average_trend=(
            "trend_value",
            "mean",
        ),
        return_1m=(
            "return_1m",
            "mean",
        ),
        return_3m=(
            "return_3m",
            "mean",
        ),
        return_6m=(
            "return_6m",
            "mean",
        ),
        return_1y=(
            "return_1y",
            "mean",
        ),
    )
    .reset_index()
)


category_summary = (
    category_summary.sort_values(
        by=[
            "average_score",
            "return_6m",
        ],
        ascending=[
            False,
            False,
        ],
        na_position="last",
    )
    .reset_index(drop=True)
)


# ============================================================
# CATEGORY LEADERS
# ============================================================

st.subheader(
    "Category Leaders"
)


for _, row in (
    category_summary.iterrows()
):

    category = (
        row.get("category")
        or "Other"
    )

    average_score = (
        row.get(
            "average_score"
        )
    )

    average_trend = (
        row.get(
            "average_trend"
        )
    )

    icon = market_icon(
        average_trend
    )

    label = market_label(
        average_trend
    )

    card_html = (
        '<div class="market-card">'
        '<div class="market-header">'
        f'<div class="market-category">{icon} {category}</div>'
        f'<div class="market-score">{score(average_score)}</div>'
        '</div>'
        '<div class="market-details">'
        f'{label}'
        f' • {int(row["etfs"])} ETF'
        f'{"s" if int(row["etfs"]) != 1 else ""}'
        '<br>'
        f'1M {percent(row.get("return_1m"))}'
        ' • '
        f'6M {percent(row.get("return_6m"))}'
        ' • '
        f'1Y {percent(row.get("return_1y"))}'
        '</div>'
        '</div>'
    )

    st.markdown(
        card_html,
        unsafe_allow_html=True,
    )


# ============================================================
# SCORE RANKING
# ============================================================

st.subheader(
    "Category Score Ranking"
)


score_chart = (
    category_summary[
        [
            "category",
            "average_score",
        ]
    ]
    .dropna()
    .set_index(
        "category"
    )
)


if not score_chart.empty:

    st.bar_chart(
        score_chart,
        horizontal=True,
    )


# ============================================================
# PERFORMANCE RANKING
# ============================================================

st.subheader(
    "Category Performance"
)


time_period = st.selectbox(
    "Performance Period",
    options=[
        "1 Month",
        "3 Months",
        "6 Months",
        "1 Year",
    ],
    index=2,
)


period_map = {
    "1 Month": "return_1m",
    "3 Months": "return_3m",
    "6 Months": "return_6m",
    "1 Year": "return_1y",
}


return_column = (
    period_map[
        time_period
    ]
)


performance_df = (
    category_summary[
        [
            "category",
            return_column,
        ]
    ]
    .dropna()
    .sort_values(
        by=return_column,
        ascending=False,
    )
    .copy()
)


performance_df[
    "Return"
] = (
    performance_df[
        return_column
    ]
    * 100
)


performance_chart = (
    performance_df[
        [
            "category",
            "Return",
        ]
    ]
    .set_index(
        "category"
    )
)


if not performance_chart.empty:

    st.bar_chart(
        performance_chart,
        horizontal=True,
    )


# ============================================================
# CATEGORY DETAIL
# ============================================================

st.subheader(
    "Explore Category"
)


categories = (
    category_summary[
        "category"
    ]
    .dropna()
    .astype(str)
    .tolist()
)


selected_category = st.selectbox(
    "Category",
    options=categories,
)


category_etfs = (
    df[
        df["category"]
        == selected_category
    ]
    .copy()
)


category_etfs = (
    category_etfs.sort_values(
        by="total_score",
        ascending=False,
        na_position="last",
    )
)


# ============================================================
# CATEGORY METRICS
# ============================================================

selected_summary = (
    category_summary[
        category_summary[
            "category"
        ]
        == selected_category
    ]
)


if not selected_summary.empty:

    category_row = (
        selected_summary.iloc[0]
    )

    cat1, cat2, cat3 = (
        st.columns(3)
    )

    with cat1:

        st.metric(
            "Average Score",
            score(
                category_row.get(
                    "average_score"
                )
            ),
        )

    with cat2:

        st.metric(
            "6 Month",
            percent(
                category_row.get(
                    "return_6m"
                )
            ),
        )

    with cat3:

        st.metric(
            "1 Year",
            percent(
                category_row.get(
                    "return_1y"
                )
            ),
        )


# ============================================================
# CATEGORY ETF TABLE
# ============================================================

table = category_etfs[
    [
        "ticker",
        "fund_name",
        "trend_state",
        "total_score",
        "return_1m",
        "return_6m",
        "return_1y",
    ]
].copy()


table["trend_state"] = (
    table["trend_state"]
    .apply(
        lambda trend:
            (
                f"{TREND_ICONS.get(trend, '⚪')} "
                f"{trend}"
            )
    )
)


table["return_1m"] = (
    table["return_1m"]
    .apply(percent)
)


table["return_6m"] = (
    table["return_6m"]
    .apply(percent)
)


table["return_1y"] = (
    table["return_1y"]
    .apply(percent)
)


table.rename(
    columns={
        "ticker": "Ticker",
        "fund_name": "ETF",
        "trend_state": "Trend",
        "total_score": "Score",
        "return_1m": "1M",
        "return_6m": "6M",
        "return_1y": "1Y",
    },
    inplace=True,
)


# ============================================================
# CLICKABLE CATEGORY TABLE
# ============================================================

selection = st.dataframe(
    table,
    hide_index=True,
    width="stretch",
    on_select="rerun",
    selection_mode="single-row",
    key="markets_category_table",
    column_config={
        "Ticker":
            st.column_config.TextColumn(
                "Ticker",
                width="small",
            ),

        "ETF":
            st.column_config.TextColumn(
                "ETF",
                width="large",
            ),

        "Trend":
            st.column_config.TextColumn(
                "Trend",
                width="medium",
            ),

        "Score":
            st.column_config.NumberColumn(
                "Score",
                format="%.1f",
                width="small",
            ),

        "1M":
            st.column_config.TextColumn(
                "1M",
                width="small",
            ),

        "6M":
            st.column_config.TextColumn(
                "6M",
                width="small",
            ),

        "1Y":
            st.column_config.TextColumn(
                "1Y",
                width="small",
            ),
    },
)


selected_rows = (
    selection.selection.rows
)


if selected_rows:

    selected_index = (
        selected_rows[0]
    )

    selected_ticker = str(
        table.iloc[
            selected_index
        ]["Ticker"]
    ).strip().upper()

    st.session_state[
        "selected_etf"
    ] = selected_ticker

    action1, action2 = (
        st.columns([3, 1])
    )

    with action1:

        st.success(
            f"{selected_ticker} selected."
        )

    with action2:

        if st.button(
            "Open Details",
            type="primary",
            use_container_width=True,
        ):

            st.switch_page(
                "pages/5_Details.py"
            )


# ============================================================
# LATEST DATA
# ============================================================

st.divider()

latest_update = (
    get_latest_data_timestamp()
)

st.caption(
    f"Latest ETFTrends data: "
    f"{latest_update or 'No scan available'}"
)
