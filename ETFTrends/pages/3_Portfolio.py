"""
ETFTrends - Portfolio Builder
=============================

Generates model ETF portfolios from the current ETFTrends
SQLite scan.

The page does NOT call yfinance.

Portfolio selection is handled by:

    core.portfolio

Available strategies:

    Balanced
    Growth
    Income
    Conservative
    Momentum
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.portfolio import (
    STRATEGY_DESCRIPTIONS,
    STRATEGY_NAMES,
    generate_portfolio,
)


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="Portfolio | ETFTrends",
    page_icon="💼",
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
        max-width: 950px;
    }

    h1 {
        margin-bottom: 0.15rem;
    }

    div[data-testid="stMetric"] {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 10px;
        padding: 0.5rem 0.75rem;
    }

    .portfolio-card {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 12px;
        padding: 0.85rem 1rem;
        margin-bottom: 0.7rem;
    }

    .portfolio-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 1rem;
    }

    .portfolio-ticker {
        font-size: 1.05rem;
        font-weight: 700;
    }

    .portfolio-weight {
        font-size: 1.05rem;
        font-weight: 700;
    }

    .portfolio-name {
        margin-top: 0.2rem;
        font-size: 0.88rem;
        opacity: 0.8;
    }

    .portfolio-details {
        margin-top: 0.4rem;
        font-size: 0.85rem;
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
# HELPERS
# ============================================================

def safe_float(
    value,
) -> float | None:

    try:
        result = float(value)
    except (TypeError, ValueError):
        return None

    if pd.isna(result):
        return None

    return result


def format_money(
    value,
) -> str:

    value = safe_float(value)

    if value is None:
        return "—"

    return f"${value:,.2f}"


def format_score(
    value,
) -> str:

    value = safe_float(value)

    if value is None:
        return "—"

    return f"{value:.1f}"


def format_percent(
    value,
    decimals: int = 1,
) -> str:
    """
    Decimal value -> percentage.

    Example:

        0.035 -> 3.5%
    """

    value = safe_float(value)

    if value is None:
        return "—"

    return (
        f"{value * 100:.{decimals}f}%"
    )


def format_expense_ratio(
    value,
) -> str:
    """
    Expense ratios are stored in percentage points.

    Example:

        0.06 -> 0.06%
    """

    value = safe_float(value)

    if value is None:
        return "—"

    return f"{value:.2f}%"


def trend_icon(
    trend: str,
) -> str:

    return TREND_ICONS.get(
        trend,
        "⚪",
    )


# ============================================================
# HOLDING CARD
# ============================================================

def render_holding_card(
    holding: dict,
) -> None:

    ticker = (
        str(
            holding.get(
                "ticker",
                "",
            )
        )
        .strip()
        .upper()
    )

    name = (
        holding.get(
            "fund_name"
        )
        or ticker
    )

    sleeve = (
        holding.get(
            "sleeve"
        )
        or "Portfolio"
    )

    category = (
        holding.get(
            "category"
        )
        or "—"
    )

    trend = (
        holding.get(
            "trend_state"
        )
        or "Unknown"
    )

    weight = (
        safe_float(
            holding.get(
                "target_weight"
            )
        )
        or 0.0
    )

    score = format_score(
        holding.get(
            "total_score"
        )
    )

    amount = format_money(
        holding.get(
            "target_amount"
        )
    )

    shares = holding.get(
        "estimated_shares"
    )

    shares_text = (
        str(int(shares))
        if shares is not None
        else "—"
    )

    icon = trend_icon(
        trend
    )

    card_html = (
        '<div class="portfolio-card">'
        '<div class="portfolio-header">'
        f'<div class="portfolio-ticker">{icon} {ticker}</div>'
        f'<div class="portfolio-weight">{weight:.1f}%</div>'
        '</div>'
        f'<div class="portfolio-name">{name}</div>'
        '<div class="portfolio-details">'
        f'{sleeve} • {category}'
        '<br>'
        f'{trend} • Score {score}'
        '<br>'
        f'Target {amount} • Approx. shares {shares_text}'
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

header_col, home_col = (
    st.columns([4, 1])
)

with header_col:

    st.title(
        "💼 Portfolio Builder"
    )

    st.caption(
        "Generate a model ETF portfolio from the latest "
        "ETFTrends scores."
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
# PORTFOLIO SETTINGS
# ============================================================

st.subheader(
    "Portfolio Settings"
)


strategy = st.selectbox(
    "Strategy",
    options=STRATEGY_NAMES,
    index=0,
)


st.caption(
    STRATEGY_DESCRIPTIONS[
        strategy
    ]
)


investment_amount = (
    st.number_input(
        "Investment Amount",
        min_value=100.0,
        max_value=10_000_000.0,
        value=10_000.0,
        step=500.0,
        format="%.2f",
    )
)


exclude_bearish = st.toggle(
    "Exclude Bearish ETFs",
    value=False,
    help=(
        "When enabled, ETFs currently classified "
        "as Bearish will not be selected."
    ),
)


# ============================================================
# GENERATE
# ============================================================

generate = st.button(
    "✨ Generate Portfolio",
    type="primary",
    use_container_width=True,
)


# ============================================================
# KEEP CURRENT PORTFOLIO DURING RERUNS
# ============================================================

if generate:

    try:

        portfolio = (
            generate_portfolio(
                strategy=strategy,
                investment_amount=(
                    investment_amount
                ),
                exclude_bearish=(
                    exclude_bearish
                ),
            )
        )

        st.session_state[
            "generated_portfolio"
        ] = portfolio

    except Exception as exc:

        st.error(
            f"Unable to generate portfolio: {exc}"
        )

        st.stop()


portfolio = st.session_state.get(
    "generated_portfolio"
)


# ============================================================
# NO PORTFOLIO YET
# ============================================================

if not portfolio:

    st.info(
        "Choose a strategy and investment amount, then "
        "select **Generate Portfolio**."
    )

    st.stop()


# ============================================================
# PORTFOLIO HEADER
# ============================================================

st.divider()

generated_strategy = (
    portfolio.get(
        "strategy",
        "Portfolio",
    )
)

st.subheader(
    f"{generated_strategy} Portfolio"
)

st.caption(
    portfolio.get(
        "description",
        "",
    )
)


# ============================================================
# SUMMARY
# ============================================================

summary = portfolio.get(
    "summary",
    {},
)


summary1, summary2 = (
    st.columns(2)
)

with summary1:

    st.metric(
        "Portfolio Score",
        format_score(
            summary.get(
                "portfolio_score"
            )
        ),
    )

    st.metric(
        "Equity",
        (
            f"{safe_float(summary.get('equity_weight')) or 0:.0f}%"
        ),
    )


with summary2:

    st.metric(
        "Holdings",
        summary.get(
            "holding_count",
            0,
        ),
    )

    st.metric(
        "Fixed Income",
        (
            f"{safe_float(summary.get('fixed_income_weight')) or 0:.0f}%"
        ),
    )


# ============================================================
# COST / YIELD SUMMARY
# ============================================================

allocation1, allocation2 = (
    st.columns(2)
)

with allocation1:

    st.metric(
        "Est. Invested",
        format_money(
            summary.get(
                "estimated_invested"
            )
        ),
    )

    st.metric(
        "Portfolio Yield",
        format_percent(
            summary.get(
                "weighted_yield"
            ),
            decimals=2,
        ),
    )


with allocation2:

    st.metric(
        "Est. Cash",
        format_money(
            summary.get(
                "estimated_cash"
            )
        ),
    )

    st.metric(
        "Weighted Expense",
        format_expense_ratio(
            summary.get(
                "weighted_expense_ratio"
            )
        ),
    )


# ============================================================
# HOLDINGS
# ============================================================

st.subheader(
    "Portfolio Holdings"
)


holdings = portfolio.get(
    "holdings",
    [],
)


for holding in holdings:

    render_holding_card(
        holding
    )


# ============================================================
# ALLOCATION TABLE
# ============================================================

st.subheader(
    "Allocation"
)


if holdings:

    allocation_rows = []

    for item in holdings:

        allocation_rows.append(
            {
                "Ticker": item.get(
                    "ticker"
                ),
                "Sleeve": item.get(
                    "sleeve"
                ),
                "Weight": (
                    safe_float(
                        item.get(
                            "target_weight"
                        )
                    )
                    or 0.0
                ),
                "Target": item.get(
                    "target_amount"
                ),
                "Shares": item.get(
                    "estimated_shares"
                ),
                "Price": item.get(
                    "price"
                ),
                "Score": item.get(
                    "total_score"
                ),
            }
        )

    allocation_df = pd.DataFrame(
        allocation_rows
    )


    st.dataframe(
        allocation_df,
        hide_index=True,
        width="stretch",
        column_config={
            "Ticker":
                st.column_config.TextColumn(
                    "Ticker",
                    width="small",
                ),

            "Sleeve":
                st.column_config.TextColumn(
                    "Sleeve",
                    width="medium",
                ),

            "Weight":
                st.column_config.NumberColumn(
                    "Weight",
                    format="%.1f%%",
                    width="small",
                ),

            "Target":
                st.column_config.NumberColumn(
                    "Target",
                    format="$%.2f",
                    width="small",
                ),

            "Shares":
                st.column_config.NumberColumn(
                    "Shares",
                    format="%d",
                    width="small",
                ),

            "Price":
                st.column_config.NumberColumn(
                    "Price",
                    format="$%.2f",
                    width="small",
                ),

            "Score":
                st.column_config.NumberColumn(
                    "Score",
                    format="%.1f",
                    width="small",
                ),
        },
    )


# ============================================================
# ALLOCATION BREAKDOWN
# ============================================================

st.subheader(
    "Asset Allocation"
)


asset_rows = []

equity_weight = (
    safe_float(
        summary.get(
            "equity_weight"
        )
    )
    or 0.0
)

fixed_income_weight = (
    safe_float(
        summary.get(
            "fixed_income_weight"
        )
    )
    or 0.0
)


if equity_weight > 0:

    asset_rows.append(
        {
            "Asset Class": "Equity",
            "Weight": equity_weight,
        }
    )


if fixed_income_weight > 0:

    asset_rows.append(
        {
            "Asset Class":
                "Fixed Income",

            "Weight":
                fixed_income_weight,
        }
    )


known_weight = (
    equity_weight
    + fixed_income_weight
)


if known_weight < 99.99:

    asset_rows.append(
        {
            "Asset Class": "Other",
            "Weight": max(
                0.0,
                100.0
                - known_weight,
            ),
        }
    )


if asset_rows:

    asset_df = pd.DataFrame(
        asset_rows
    )

    st.bar_chart(
        asset_df,
        x="Asset Class",
        y="Weight",
        horizontal=True,
    )


# ============================================================
# WARNINGS
# ============================================================

warnings = portfolio.get(
    "warnings",
    [],
)


if warnings:

    with st.expander(
        "Portfolio Notes",
        expanded=False,
    ):

        for warning in warnings:

            st.warning(
                warning
            )


# ============================================================
# METHODOLOGY / DISCLAIMER
# ============================================================

with st.expander(
    "About this portfolio",
    expanded=False,
):

    st.write(
        portfolio.get(
            "description",
            "",
        )
    )

    st.write(
        "**Generated from:** "
        + portfolio.get(
            "generated_from",
            "ETFTrends",
        )
    )

    st.caption(
        portfolio.get(
            "disclaimer",
            (
                "This model portfolio is generated "
                "for research and educational use."
            ),
        )
    )


# ============================================================
# FOOTER
# ============================================================

st.divider()

st.caption(
    "Portfolio selections use the latest ETFTrends data "
    "stored in SQLite. Refresh market data from the Home "
    "page before generating a new portfolio when you want "
    "updated scores."
)
