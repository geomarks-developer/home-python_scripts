"""
ETFTrends
=========

Mobile-friendly ETF market summary.

Architecture rule:

    Normal page load
        ↓
    SQLite only

    Refresh Market Data
        ↓
    scanner.py
        ↓
    yfinance
        ↓
    calculations
        ↓
    SQLite

Opening this page does NOT normally:
- call yfinance
- calculate technical indicators
- calculate scores
- scan the ETF universe

Market-data refreshes are handled by core.scanner.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from core.database import (
    get_all_etf_states,
    get_database_summary,
    get_latest_data_timestamp,
    get_unacknowledged_changes,
    initialize_database,
)

from core.scanner import scan_universe


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="ETFTrends",
    page_icon="📈",
    layout="centered",
    initial_sidebar_state="collapsed",
)


# ============================================================
# DATABASE INITIALIZATION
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

TREND_ORDER = [
    "Strong Bullish",
    "Bullish",
    "Accumulation",
    "Extended",
    "Weakening",
    "Bearish",
    "Unknown",
]


# ============================================================
# CSS
# ============================================================

st.markdown(
    """
    <style>

    /* -------------------------------------------------------
       Main container
       ------------------------------------------------------- */

    .block-container {
        padding-top: 1.25rem;
        padding-bottom: 3rem;
        max-width: 900px;
    }

    /* -------------------------------------------------------
       Reduce excess header spacing
       ------------------------------------------------------- */

    h1 {
        margin-bottom: 0.15rem;
    }

    h2 {
        margin-top: 1.2rem;
        margin-bottom: 0.6rem;
    }

    h3 {
        margin-top: 1rem;
        margin-bottom: 0.5rem;
    }

    /* -------------------------------------------------------
       ETF card
       ------------------------------------------------------- */

    .etf-card {
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 12px;
        padding: 0.85rem 1rem;
        margin-bottom: 0.65rem;
    }

    .etf-card-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 1rem;
    }

    .etf-ticker {
        font-size: 1.05rem;
        font-weight: 700;
    }

    .etf-score {
        font-size: 1.05rem;
        font-weight: 700;
    }

    .etf-name {
        margin-top: 0.2rem;
        font-size: 0.88rem;
        opacity: 0.8;
    }

    .etf-details {
        margin-top: 0.4rem;
        font-size: 0.88rem;
    }

    /* -------------------------------------------------------
       Trend count cards
       ------------------------------------------------------- */

    .trend-card {
        text-align: center;
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 12px;
        padding: 0.65rem 0.25rem;
        min-height: 82px;
    }

    .trend-count {
        font-size: 1.35rem;
        font-weight: 700;
    }

    .trend-label {
        font-size: 0.72rem;
        opacity: 0.8;
        line-height: 1.1rem;
    }

    /* -------------------------------------------------------
       Mobile adjustments
       ------------------------------------------------------- */

    @media (max-width: 640px) {

        .block-container {
            padding-left: 0.8rem;
            padding-right: 0.8rem;
        }

        .etf-card {
            padding: 0.75rem;
        }

        .etf-name {
            font-size: 0.82rem;
        }

        .etf-details {
            font-size: 0.82rem;
        }
    }

    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# CACHED SQLITE READS
# ============================================================

@st.cache_data(ttl=300)
def load_etf_states() -> pd.DataFrame:
    """
    Load calculated ETF data from SQLite.

    This function does not make market-data requests.
    """

    rows = get_all_etf_states()

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows)


@st.cache_data(ttl=300)
def load_database_summary() -> dict:
    """
    Load database statistics from SQLite.
    """

    return get_database_summary()


@st.cache_data(ttl=300)
def load_trend_changes() -> list[dict]:
    """
    Load unacknowledged ETF trend changes.
    """

    return get_unacknowledged_changes()


# ============================================================
# DISPLAY HELPERS
# ============================================================

def trend_icon(
    trend: str | None,
) -> str:
    """
    Return the icon for a trend state.
    """

    return TREND_ICONS.get(
        str(trend),
        "⚪",
    )


def trend_display(
    trend: str | None,
) -> str:
    """
    Return icon + trend label.
    """

    trend = (
        str(trend)
        if trend
        else "Unknown"
    )

    return (
        f"{trend_icon(trend)} {trend}"
    )


def format_timestamp(
    value: str | None,
) -> str:
    """
    Convert database timestamp to readable format.
    """

    if not value:
        return "Never"

    try:

        dt = datetime.fromisoformat(
            value
        )

        return dt.strftime(
            "%b %d, %Y %I:%M %p"
        )

    except (TypeError, ValueError):

        return str(value)


def format_percent(
    value,
    decimals: int = 1,
) -> str:
    """
    Format a decimal return/yield as a percentage.

    Example:
        0.052 -> 5.2%
    """

    try:

        value = float(value)

    except (TypeError, ValueError):

        return "—"

    if pd.isna(value):
        return "—"

    return (
        f"{value * 100:.{decimals}f}%"
    )


def format_expense_ratio(
    value,
) -> str:
    """
    Format expense ratio.

    ETFTrends stores expense ratios as percentage points.

    Example:
        0.06 -> 0.06%
    """

    try:

        value = float(value)

    except (TypeError, ValueError):

        return "—"

    if pd.isna(value):
        return "—"

    return f"{value:.2f}%"


def format_score(
    value,
) -> str:
    """
    Format ETFTrends score.
    """

    try:

        value = float(value)

    except (TypeError, ValueError):

        return "—"

    if pd.isna(value):
        return "—"

    return f"{value:.1f}"


# ============================================================
# ETF CARD
# ============================================================

def render_etf_card(
    row: pd.Series,
) -> None:
    """
    Render a compact mobile-friendly ETF summary card.
    """

    ticker = str(row.get("ticker", "") or "")
    name = str(row.get("fund_name", "") or "")
    category = str(row.get("category", "") or "")
    trend = str(row.get("trend_state", "Unknown") or "Unknown")

    score = format_score(
        row.get("total_score")
    )

    return_1m = format_percent(
        row.get("return_1m")
    )

    return_1y = format_percent(
        row.get("return_1y")
    )

    icon = trend_icon(trend)

    card_html = (
        '<div class="etf-card">'
        '<div class="etf-card-header">'
        f'<div class="etf-ticker">{icon} {ticker}</div>'
        f'<div class="etf-score">{score}</div>'
        '</div>'
        f'<div class="etf-name">{name}</div>'
        '<div class="etf-details">'
        f'{trend} &nbsp; • &nbsp; {category}'
        '<br>'
        f'1M {return_1m} &nbsp; • &nbsp; 1Y {return_1y}'
        '</div>'
        '</div>'
    )

    st.markdown(
        card_html,
        unsafe_allow_html=True,
    )

# ============================================================
# HEADER
# ============================================================

st.title("📈 ETFTrends")

st.caption(
    "Trend, momentum, performance, and ETF quality "
    "in one mobile-friendly view."
)


# ============================================================
# DATABASE DATA
# ============================================================

df = load_etf_states()

database_summary = (
    load_database_summary()
)

latest_update = (
    get_latest_data_timestamp()
)


# ================================================
# REFRESH STATUS
# ============================================================

st.caption(
    "Market data updated: "
    f"{format_timestamp(latest_update)}"
)


# ============================================================
# REFRESH MARKET DATA
# ============================================================

if st.button(
    "🔄 Refresh Market Data",
    type="primary",
    use_container_width=True,
):

    progress = st.progress(
        0
    )

    status = st.empty()

    try:

        status.info(
            "Refreshing ETF market data..."
        )

        result = scan_universe(
            verbose=False
        )

        progress.progress(
            100
        )

        if result["failed"] == 0:

            status.success(
                f"Updated "
                f"{result['successful']} ETFs."
            )

        else:

            status.warning(
                f"Updated "
                f"{result['successful']} ETFs. "
                f"{result['failed']} failed."
            )

            if result["errors"]:

                with st.expander(
                    "View refresh errors"
                ):

                    for error in result["errors"]:

                        st.write(
                            f"**{error['ticker']}**: "
                            f"{error['error']}"
                        )

        st.cache_data.clear()

        st.rerun()

    except Exception as exc:

        progress.empty()

        status.error(
            f"Refresh failed: {exc}"
        )


# ============================================================
# NO DATA
# ============================================================

if df.empty:

    st.warning(
        "ETFTrends does not have any scanned ETF data yet."
    )

    st.info(
        "Use **Refresh Market Data** above to run the "
        "first ETF universe scan."
    )

    st.stop()


# ============================================================
# MARKET SNAPSHOT
# ============================================================

st.subheader("Market Snapshot")


# ------------------------------------------------------------
# TOP-LEVEL METRICS
# ------------------------------------------------------------

metric_col1, metric_col2 = (
    st.columns(2)
)

with metric_col1:

    st.metric(
        "ETFs",
        len(df),
    )

with metric_col2:

    average_score = pd.to_numeric(
        df.get(
            "total_score"
        ),
        errors="coerce",
    ).mean()

    st.metric(
        "Average Score",
        (
            f"{average_score:.1f}"
            if pd.notna(
                average_score
            )
            else "—"
        ),
    )


# ============================================================
# TREND DISTRIBUTION
# ============================================================

trend_counts = (
    df["trend_state"]
    .fillna("Unknown")
    .value_counts()
    .to_dict()
)

trend_columns = st.columns(
    3
)

for index, trend in enumerate(
    TREND_ORDER
):

    count = int(
        trend_counts.get(
            trend,
            0,
        )
    )

    if count == 0:
        continue

    column = trend_columns[
        index % 3
    ]

    with column:

        st.markdown(
            f"""
            <div class="trend-card">
                <div class="trend-count">
                    {trend_icon(trend)} {count}
                </div>
                <div class="trend-label">
                    {trend}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ============================================================
# TOP ETFs
# ============================================================

st.subheader("🏆 Top ETFs")

top_etfs = (
    df.copy()
    .assign(
        _score=pd.to_numeric(
            df["total_score"],
            errors="coerce",
        )
    )
    .sort_values(
        by="_score",
        ascending=False,
    )
    .head(5)
)

for _, row in top_etfs.iterrows():

    render_etf_card(
        row
    )


# ============================================================
# STRONG BULLISH
# ============================================================

strong_bullish = (
    df[
        df["trend_state"]
        == "Strong Bullish"
    ]
    .copy()
)

if not strong_bullish.empty:

    strong_bullish[
        "_score"
    ] = pd.to_numeric(
        strong_bullish[
            "total_score"
        ],
        errors="coerce",
    )

    strong_bullish = (
        strong_bullish.sort_values(
            by="_score",
            ascending=False,
        )
    )

    st.subheader(
        "🟢 Strong Bullish"
    )

    for _, row in (
        strong_bullish.iterrows()
    ):

        render_etf_card(
            row
        )


# ============================================================
# WEAKENING
# ============================================================

weakening = (
    df[
        df["trend_state"]
        == "Weakening"
    ]
    .copy()
)

if not weakening.empty:

    weakening[
        "_score"
    ] = pd.to_numeric(
        weakening[
            "total_score"
        ],
        errors="coerce",
    )

    weakening = (
        weakening.sort_values(
            by="_score",
            ascending=False,
        )
    )

    st.subheader(
        "🟠 Weakening"
    )

    with st.expander(
        f"View {len(weakening)} weakening ETFs",
        expanded=False,
    ):

        for _, row in (
            weakening.iterrows()
        ):

            render_etf_card(
                row
            )


# ============================================================
# BEARISH
# ============================================================

bearish = (
    df[
        df["trend_state"]
        == "Bearish"
    ]
    .copy()
)

if not bearish.empty:

    bearish[
        "_score"
    ] = pd.to_numeric(
        bearish[
            "total_score"
        ],
        errors="coerce",
    )

    bearish = bearish.sort_values(
        by="_score",
        ascending=False,
    )

    st.subheader(
        "🔴 Bearish"
    )

    with st.expander(
        f"View {len(bearish)} bearish ETFs",
        expanded=False,
    ):

        for _, row in (
            bearish.iterrows()
        ):

            render_etf_card(
                row
            )


# ============================================================
# RECENT TREND CHANGES
# ============================================================

st.subheader(
    "🔔 Recent Trend Changes"
)

changes = load_trend_changes()

if not changes:

    st.caption(
        "No new trend changes."
    )

else:

    for change in changes[:10]:

        ticker = change.get(
            "ticker",
            ""
        )

        previous = change.get(
            "previous_state",
            "Unknown",
        )

        new = change.get(
            "new_state",
            "Unknown",
        )

        previous_score = (
            format_score(
                change.get(
                    "previous_score"
                )
            )
        )

        new_score = (
            format_score(
                change.get(
                    "new_score"
                )
            )
        )

        st.markdown(
            f"""
            **{ticker}**

            {trend_display(previous)}
            → {trend_display(new)}

            Score: {previous_score} → {new_score}
            """
        )


# ============================================================
# DATABASE / APP STATUS
# ============================================================

with st.expander(
    "ETFTrends Status",
    expanded=False,
):

    st.write(
        f"**ETFs stored:** "
        f"{database_summary.get('etf_count', 0)}"
    )

    st.write(
        f"**Watchlist:** "
        f"{database_summary.get('watchlist_count', 0)}"
    )

    st.write(
        f"**Scans recorded:** "
        f"{database_summary.get('scan_count', 0)}"
    )

    st.write(
        "**Latest data:** "
        f"{format_timestamp(latest_update)}"
    )

    st.caption(
        "Normal ETFTrends pages read SQLite. "
        "Market-data requests are made only during a refresh."
    )
