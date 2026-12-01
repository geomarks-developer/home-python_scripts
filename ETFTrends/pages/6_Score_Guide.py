"""
ETFTrends - Score Guide
=======================

Explains how ETFTrends calculates its 100-point ETF score
and how the trend-state classifications should be interpreted.

This page is informational only.

It does NOT:
- call yfinance
- query SQLite
- calculate scores
- refresh market data
"""

from __future__ import annotations

import streamlit as st


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="Score Guide | ETFTrends",
    page_icon="📖",
    layout="centered",
    initial_sidebar_state="collapsed",
)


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

    .score-box {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 12px;
        padding: 0.9rem 1rem;
        margin-bottom: 0.75rem;
    }

    .score-title {
        font-size: 1.05rem;
        font-weight: 700;
    }

    .score-detail {
        margin-top: 0.25rem;
        font-size: 0.88rem;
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
# HEADER
# ============================================================

header_col, home_col = st.columns(
    [5, 1]
)

with header_col:

    st.title("📖 ETFTrends Score Guide")

    st.caption(
        "How ETFTrends evaluates trend, momentum, "
        "performance, and ETF quality."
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
# OVERVIEW
# ============================================================

st.subheader("ETFTrends Score")

st.write(
    """
    ETFTrends assigns each scanned ETF a score from **0 to 100**.

    The goal of the score is to combine several different aspects
    of an ETF into one consistent ranking while still making the
    individual components visible.

    The four components are:
    """
)


# ============================================================
# SCORE STRUCTURE
# ============================================================

score1, score2 = st.columns(2)

with score1:

    st.metric(
        "Trend",
        "35 points",
    )

    st.metric(
        "Momentum",
        "25 points",
    )


with score2:

    st.metric(
        "Performance",
        "20 points",
    )

    st.metric(
        "ETF Quality",
        "20 points",
    )


st.markdown("### Total: 100 points")


# ============================================================
# TREND
# ============================================================

st.divider()

st.header("1. Trend")

st.caption(
    "Maximum: 35 points"
)

st.write(
    """
    Trend receives the largest weight in the ETFTrends model.

    ETFTrends compares the current ETF price with its 50-day and
    200-day moving averages and also compares the two moving
    averages with each other.
    """
)


st.markdown(
    """
    <div class="score-box">
        <div class="score-title">
            Price vs. 200-Day Average
        </div>
        <div class="score-detail">
            Maximum: 15 points
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


st.markdown(
    """
    <div class="score-box">
        <div class="score-title">
            Price vs. 50-Day Average
        </div>
        <div class="score-detail">
            Maximum: 10 points
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


st.markdown(
    """
    <div class="score-box">
        <div class="score-title">
            50-Day vs. 200-Day Average
        </div>
        <div class="score-detail">
            Maximum: 10 points
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


st.write(
    """
    The strongest trend configuration is generally:

    **Price > 50-Day Average > 200-Day Average**
    """
)


with st.expander(
    "View Trend Scoring Thresholds",
):

    st.markdown(
        """
        **Price vs. 200-Day Average — 15 points**

        - +10% or more: **15**
        - +5% to +10%: **13**
        - 0% to +5%: **11**
        - -5% to 0%: **6**
        - -10% to -5%: **3**
        - Below -10%: **0**

        **Price vs. 50-Day Average — 10 points**

        - +5% or more: **10**
        - +2% to +5%: **9**
        - 0% to +2%: **8**
        - -2% to 0%: **5**
        - -5% to -2%: **2**
        - Below -5%: **0**

        **50-Day vs. 200-Day Average — 10 points**

        - +5% or more: **10**
        - +2% to +5%: **9**
        - 0% to +2%: **8**
        - -2% to 0%: **4**
        - -5% to -2%: **2**
        - Below -5%: **0**
        """
    )


# ============================================================
# MOMENTUM
# ============================================================

st.divider()

st.header("2. Momentum")

st.caption(
    "Maximum: 25 points"
)

st.write(
    """
    Momentum looks at shorter-term market behavior.

    ETFTrends uses RSI, MACD, and approximately one month of
    price performance.
    """
)


momentum1, momentum2, momentum3 = st.columns(3)

with momentum1:

    st.metric(
        "RSI",
        "10 pts",
    )

with momentum2:

    st.metric(
        "MACD",
        "8 pts",
    )

with momentum3:

    st.metric(
        "1-Month",
        "7 pts",
    )


st.write(
    """
    ETFTrends does not simply reward the highest RSI.

    The model gives its strongest RSI score to an ETF showing
    healthy positive momentum without already being extremely
    extended.
    """
)


with st.expander(
    "View Momentum Scoring Thresholds",
):

    st.markdown(
        """
        **RSI — 10 points**

        - RSI 50–65: **10**
        - RSI 45–50: **8**
        - RSI 65–70: **8**
        - RSI 40–45: **5**
        - RSI 70–75: **5**
        - RSI 30–40: **2**
        - RSI 75–80: **2**
        - Other readings: **0**

        **MACD — 8 points**

        - MACD above Signal: **8**
        - MACD approximately equal to Signal: **4**
        - Otherwise: **0**

        **1-Month Return — 7 points**

        - +8% or more: **7**
        - +5% to +8%: **6**
        - +2% to +5%: **5**
        - 0% to +2%: **4**
        - -3% to 0%: **2**
        - -5% to -3%: **1**
        - Below -5%: **0**
        """
    )


# ============================================================
# PERFORMANCE
# ============================================================

st.divider()

st.header("3. Performance")

st.caption(
    "Maximum: 20 points"
)

st.write(
    """
    Performance measures whether strength has persisted beyond
    the most recent few weeks.

    Longer periods receive progressively more weight.
    """
)


performance1, performance2, performance3 = (
    st.columns(3)
)

with performance1:

    st.metric(
        "3-Month",
        "5 pts",
    )

with performance2:

    st.metric(
        "6-Month",
        "7 pts",
    )

with performance3:

    st.metric(
        "1-Year",
        "8 pts",
    )


with st.expander(
    "View Performance Scoring Thresholds",
):

    st.markdown(
        """
        **3-Month Return — 5 points**

        - +10% or more: **5**
        - +6% to +10%: **4**
        - +2% to +6%: **3**
        - 0% to +2%: **2**
        - -5% to 0%: **1**
        - Below -5%: **0**

        **6-Month Return — 7 points**

        - +15% or more: **7**
        - +10% to +15%: **6**
        - +5% to +10%: **5**
        - 0% to +5%: **3**
        - -5% to 0%: **1**
        - Below -5%: **0**

        **1-Year Return — 8 points**

        - +20% or more: **8**
        - +15% to +20%: **7**
        - +10% to +15%: **6**
        - +5% to +10%: **5**
        - 0% to +5%: **3**
        - -10% to 0%: **1**
        - Below -10%: **0**
        """
    )


# ============================================================
# ETF QUALITY
# ============================================================

st.divider()

st.header("4. ETF Quality")

st.caption(
    "Maximum: 20 points"
)

st.write(
    """
    ETF Quality looks at characteristics of the fund itself rather
    than price direction.

    The current ETFTrends model evaluates cost, fund size, and
    trading liquidity.
    """
)


quality1, quality2, quality3 = (
    st.columns(3)
)

with quality1:

    st.metric(
        "Expense Ratio",
        "8 pts",
    )

with quality2:

    st.metric(
        "Fund Assets",
        "6 pts",
    )

with quality3:

    st.metric(
        "Avg Volume",
        "6 pts",
    )


with st.expander(
    "View ETF Quality Scoring Thresholds",
):

    st.markdown(
        """
        **Expense Ratio — 8 points**

        - 0.05% or less: **8**
        - 0.05%–0.10%: **7**
        - 0.10%–0.20%: **6**
        - 0.20%–0.35%: **4**
        - 0.35%–0.50%: **2**
        - 0.50%–0.75%: **1**
        - Above 0.75%: **0**

        **Total Assets — 6 points**

        - $50B or more: **6**
        - $10B–$50B: **5**
        - $5B–$10B: **4**
        - $1B–$5B: **3**
        - $500M–$1B: **2**
        - $100M–$500M: **1**
        - Below $100M: **0**

        **Average Daily Volume — 6 points**

        - 10M+ shares: **6**
        - 5M–10M: **5**
        - 1M–5M: **4**
        - 500K–1M: **3**
        - 100K–500K: **2**
        - 50K–100K: **1**
        - Below 50K: **0**
        """
    )


# ============================================================
# SCORE RATINGS
# ============================================================

st.divider()

st.header("Overall Score Ratings")

st.write(
    """
    The numerical score is also translated into a simpler
    ETFTrends rating.
    """
)


rating_data = [
    {
        "Score": "85–100",
        "Rating": "Excellent",
    },
    {
        "Score": "75–84.9",
        "Rating": "Strong",
    },
    {
        "Score": "65–74.9",
        "Rating": "Good",
    },
    {
        "Score": "50–64.9",
        "Rating": "Neutral",
    },
    {
        "Score": "35–49.9",
        "Rating": "Weak",
    },
    {
        "Score": "Below 35",
        "Rating": "Poor",
    },
]


st.dataframe(
    rating_data,
    hide_index=True,
    width="stretch",
)


# ============================================================
# TREND STATES
# ============================================================

st.divider()

st.header("Trend States")

st.write(
    """
    Trend State and ETFTrends Score are related but they are not
    the same thing.

    **Trend State** describes the ETF's current technical
    configuration.

    **ETFTrends Score** combines trend with momentum, performance,
    and ETF quality.
    """
)


st.markdown(
    """
    ### 🟢 Strong Bullish

    Price is above the 50-day average, the 50-day average is above
    the 200-day average, and RSI remains below the Extended threshold.

    ### 🟢 Bullish

    Price and moving averages remain generally aligned positively,
    but the ETF does not meet the Strong Bullish rules.

    ### 🔵 Accumulation

    Price has moved above the 50-day average but remains below the
    200-day average.

    ### 🟡 Extended

    Price is above both moving averages while RSI is 70 or higher.

    This represents strong price behavior but potentially stretched
    short-term momentum.

    ### 🟠 Weakening

    Price has fallen below the 50-day average while remaining at or
    above the 200-day average, or the ETF otherwise fails the stronger
    trend configurations.

    ### 🔴 Bearish

    Price is below both major moving averages and the 50-day average
    is below the 200-day average.
    """
)


# ============================================================
# WHAT IS NOT SCORED
# ============================================================

st.divider()

st.header("What ETFTrends Does Not Reward Directly")

st.write(
    """
    **Dividend yield is not part of the 100-point ETF score.**

    Yield is displayed throughout ETFTrends and is used by the Income
    portfolio strategy, but a high yield does not automatically make
    an ETF higher quality.

    This helps keep growth ETFs, broad-market ETFs, bond ETFs, and
    dividend ETFs more comparable within the core scoring model.
    """
)


# ============================================================
# PORTFOLIO SCORE
# ============================================================

st.divider()

st.header("Portfolio Builder")

st.write(
    """
    The Portfolio Builder uses the ETFTrends score as one input when
    choosing ETFs.

    Portfolio strategies then apply additional preferences for
    categories, asset classes, momentum, performance, yield, and ETF
    quality depending on the selected strategy.

    The generated portfolio score is the target-weighted average of
    the ETFTrends scores of the selected holdings.
    """
)


# ============================================================
# INTERPRETATION
# ============================================================

st.divider()

st.header("How to Use the Score")

st.write(
    """
    ETFTrends works best as a **comparison and screening tool**.

    A high score indicates that an ETF currently aligns well with the
    factors emphasized by the ETFTrends model. It does not guarantee
    future performance.

    Looking at the score together with the Trend State, component
    scores, ETF category, expense ratio, and performance history gives
    a more complete picture than relying on the overall number alone.
    """
)


# ============================================================
# FOOTER
# ============================================================

st.divider()

st.caption(
    "ETFTrends scores and model portfolios are intended for "
    "research and educational use. They are not personalized "
    "investment advice."
)
