"""
ETFTrends - Portfolio Engine
============================

Generates model ETF portfolios using ETFTrends data stored in SQLite.

Available strategies:

    Balanced
    Growth
    Income
    Conservative
    Momentum

The engine uses:

    ETFTrends total score
    trend state
    category
    asset class
    expense ratio
    dividend yield
    recent returns
    liquidity

Design goals:

    Avoid selecting several nearly interchangeable broad-market ETFs.
    Favor higher-scoring ETFs within each portfolio sleeve.
    Apply strategy-specific category and asset-class preferences.
    Normalize target weights to exactly 100%.
    Optionally calculate dollar allocations and estimated whole shares.

This module does NOT:

    Call yfinance
    Refresh market data
    Place trades
    Provide personalized investment advice

Generated portfolios are model outputs for research and educational use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import math

import pandas as pd

from core.database import (
    get_all_etf_states,
    initialize_database,
)


# ============================================================
# CONSTANTS
# ============================================================

VALID_TRENDS = {
    "Strong Bullish",
    "Bullish",
    "Accumulation",
    "Extended",
    "Weakening",
    "Bearish",
    "Unknown",
}

TREND_BONUSES = {
    "Strong Bullish": 12.0,
    "Bullish": 8.0,
    "Accumulation": 4.0,
    "Extended": 2.0,
    "Weakening": -4.0,
    "Bearish": -10.0,
    "Unknown": -2.0,
}

STRATEGY_NAMES = [
    "Balanced",
    "Growth",
    "Income",
    "Conservative",
    "Momentum",
]


# ============================================================
# PORTFOLIO SLEEVE
# ============================================================

@dataclass(frozen=True)
class PortfolioSleeve:
    """
    One target allocation inside a model portfolio.
    """

    name: str
    weight: float
    categories: tuple[str, ...] = ()
    asset_classes: tuple[str, ...] = ()
    preferred_categories: tuple[str, ...] = ()


# ============================================================
# STRATEGY DEFINITIONS
# ============================================================

STRATEGY_SLEEVES: dict[str, list[PortfolioSleeve]] = {
    "Balanced": [
        PortfolioSleeve(
            name="U.S. Core",
            weight=35.0,
            categories=(
                "Broad Market",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="Dividend Equity",
            weight=20.0,
            categories=(
                "Dividend",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="International Equity",
            weight=15.0,
            categories=(
                "International",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="Fixed Income",
            weight=20.0,
            categories=(
                "Bonds",
            ),
            asset_classes=(
                "Fixed Income",
            ),
        ),
        PortfolioSleeve(
            name="Sector Diversifier",
            weight=10.0,
            categories=(
                "Technology",
                "Healthcare",
                "Financials",
                "Energy",
                "Real Estate",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
    ],

    "Growth": [
        PortfolioSleeve(
            name="Growth Core",
            weight=35.0,
            categories=(
                "Growth",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="U.S. Core",
            weight=25.0,
            categories=(
                "Broad Market",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="Technology",
            weight=20.0,
            categories=(
                "Technology",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="International Equity",
            weight=10.0,
            categories=(
                "International",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="Growth Diversifier",
            weight=10.0,
            categories=(
                "Healthcare",
                "Financials",
                "Energy",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
    ],

    "Income": [
        PortfolioSleeve(
            name="Dividend Core",
            weight=40.0,
            categories=(
                "Dividend",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="Fixed Income",
            weight=30.0,
            categories=(
                "Bonds",
            ),
            asset_classes=(
                "Fixed Income",
            ),
        ),
        PortfolioSleeve(
            name="U.S. Core",
            weight=15.0,
            categories=(
                "Broad Market",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="Real Estate",
            weight=10.0,
            categories=(
                "Real Estate",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="Value Equity",
            weight=5.0,
            categories=(
                "Value",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
    ],

    "Conservative": [
        PortfolioSleeve(
            name="Fixed Income",
            weight=45.0,
            categories=(
                "Bonds",
            ),
            asset_classes=(
                "Fixed Income",
            ),
        ),
        PortfolioSleeve(
            name="U.S. Core",
            weight=25.0,
            categories=(
                "Broad Market",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="Dividend Equity",
            weight=15.0,
            categories=(
                "Dividend",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="International Equity",
            weight=10.0,
            categories=(
                "International",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
        PortfolioSleeve(
            name="Value Equity",
            weight=5.0,
            categories=(
                "Value",
            ),
            asset_classes=(
                "Equity",
            ),
        ),
    ],

    "Momentum": [
        PortfolioSleeve(
            name="Momentum Leader 1",
            weight=25.0,
        ),
        PortfolioSleeve(
            name="Momentum Leader 2",
            weight=20.0,
        ),
        PortfolioSleeve(
            name="Momentum Leader 3",
            weight=20.0,
        ),
        PortfolioSleeve(
            name="Momentum Leader 4",
            weight=15.0,
        ),
        PortfolioSleeve(
            name="Momentum Leader 5",
            weight=10.0,
        ),
        PortfolioSleeve(
            name="Momentum Leader 6",
            weight=10.0,
        ),
    ],
}


# ============================================================
# STRATEGY DESCRIPTIONS
# ============================================================

STRATEGY_DESCRIPTIONS = {
    "Balanced": (
        "Mixes U.S. equities, dividend equities, international "
        "equities, fixed income, and one sector diversifier."
    ),
    "Growth": (
        "Emphasizes growth-oriented and technology ETFs while "
        "retaining broad-market and international exposure."
    ),
    "Income": (
        "Emphasizes dividend and fixed-income ETFs, with smaller "
        "allocations to broad-market, real-estate, and value ETFs."
    ),
    "Conservative": (
        "Places the largest target allocation in fixed income and "
        "uses broad-market, dividend, international, and value ETFs "
        "for the equity allocation."
    ),
    "Momentum": (
        "Selects current ETFTrends leaders while limiting repeated "
        "categories. This strategy can change more frequently."
    ),
}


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
    except (TypeError, ValueError):
        return default

    if math.isnan(result):
        return default

    return result


def _safe_text(
    value: Any,
    default: str = "",
) -> str:
    """
    Convert a value to a cleaned string.
    """

    if value is None:
        return default

    result = str(value).strip()

    return result or default


def _normalized_text(
    value: Any,
) -> str:
    """
    Normalize text for comparisons.
    """

    return _safe_text(value).casefold()


# ============================================================
# LOAD AND NORMALIZE ETF DATA
# ============================================================

def load_portfolio_candidates() -> pd.DataFrame:
    """
    Load the latest ETF records from SQLite.
    """

    initialize_database()

    rows = get_all_etf_states()

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)

    required_text_columns = [
        "ticker",
        "fund_name",
        "category",
        "asset_class",
        "trend_state",
        "score_rating",
    ]

    required_numeric_columns = [
        "price",
        "total_score",
        "trend_score",
        "momentum_score",
        "performance_score",
        "quality_score",
        "return_1m",
        "return_3m",
        "return_6m",
        "return_1y",
        "expense_ratio",
        "dividend_yield",
        "total_assets",
        "average_volume",
    ]

    for column in required_text_columns:
        if column not in df.columns:
            df[column] = ""

        df[column] = (
            df[column]
            .fillna("")
            .astype(str)
            .str.strip()
        )

    for column in required_numeric_columns:
        if column not in df.columns:
            df[column] = None

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    df["ticker"] = (
        df["ticker"]
        .str.upper()
    )

    df = df[
        df["ticker"] != ""
    ].copy()

    df = df.drop_duplicates(
        subset=["ticker"],
        keep="first",
    )

    return df.reset_index(drop=True)


# ============================================================
# CANDIDATE RANKING
# ============================================================

def calculate_candidate_rank(
    row: pd.Series,
    strategy: str,
) -> float:
    """
    Calculate a strategy-specific ranking score.

    This score is used only to choose ETFs within portfolio
    sleeves. It does not replace the displayed ETFTrends score.
    """

    total_score = _safe_float(
        row.get("total_score"),
        0.0,
    ) or 0.0

    momentum_score = _safe_float(
        row.get("momentum_score"),
        0.0,
    ) or 0.0

    performance_score = _safe_float(
        row.get("performance_score"),
        0.0,
    ) or 0.0

    quality_score = _safe_float(
        row.get("quality_score"),
        0.0,
    ) or 0.0

    return_1m = _safe_float(
        row.get("return_1m"),
        0.0,
    ) or 0.0

    return_6m = _safe_float(
        row.get("return_6m"),
        0.0,
    ) or 0.0

    return_1y = _safe_float(
        row.get("return_1y"),
        0.0,
    ) or 0.0

    dividend_yield = _safe_float(
        row.get("dividend_yield"),
        0.0,
    ) or 0.0

    expense_ratio = _safe_float(
        row.get("expense_ratio")
    )

    trend_state = _safe_text(
        row.get("trend_state"),
        "Unknown",
    )

    category = _safe_text(
        row.get("category")
    )

    asset_class = _safe_text(
        row.get("asset_class")
    )

    rank = total_score

    rank += TREND_BONUSES.get(
        trend_state,
        -2.0,
    )

    # Lower expenses receive a modest bonus.
    if expense_ratio is not None:
        rank += max(
            0.0,
            4.0 - expense_ratio * 5.0,
        )

    if strategy == "Growth":
        rank += momentum_score * 0.30
        rank += performance_score * 0.25
        rank += return_1y * 20.0

        if category in {
            "Growth",
            "Technology",
        }:
            rank += 8.0

    elif strategy == "Income":
        rank += quality_score * 0.30
        rank += dividend_yield * 250.0

        if category in {
            "Dividend",
            "Bonds",
            "Real Estate",
            "Value",
        }:
            rank += 7.0

    elif strategy == "Conservative":
        rank += quality_score * 0.40

        if asset_class == "Fixed Income":
            rank += 12.0

        if category in {
            "Broad Market",
            "Dividend",
            "Value",
        }:
            rank += 5.0

        if trend_state == "Bearish":
            rank -= 5.0

    elif strategy == "Momentum":
        rank += momentum_score * 0.70
        rank += performance_score * 0.55
        rank += return_1m * 35.0
        rank += return_6m * 15.0
        rank += return_1y * 10.0

        if trend_state == "Strong Bullish":
            rank += 10.0

        if trend_state == "Extended":
            rank -= 3.0

    else:
        rank += quality_score * 0.20
        rank += performance_score * 0.15

    return round(rank, 4)


# ============================================================
# SLEEVE FILTERING
# ============================================================

def _filter_for_sleeve(
    candidates: pd.DataFrame,
    sleeve: PortfolioSleeve,
) -> pd.DataFrame:
    """
    Filter candidates for a requested portfolio sleeve.
    """

    filtered = candidates.copy()

    if sleeve.categories:
        filtered = filtered[
            filtered["category"].isin(
                sleeve.categories
            )
        ]

    if sleeve.asset_classes:
        filtered = filtered[
            filtered["asset_class"].isin(
                sleeve.asset_classes
            )
        ]

    return filtered


# ============================================================
# SELECT ONE ETF
# ============================================================

def _select_best_candidate(
    candidates: pd.DataFrame,
    sleeve: PortfolioSleeve,
    strategy: str,
    used_tickers: set[str],
    used_categories: set[str],
) -> dict[str, Any] | None:
    """
    Select the highest-ranked eligible ETF for one sleeve.
    """

    if candidates.empty:
        return None

    available = candidates[
        ~candidates["ticker"].isin(
            used_tickers
        )
    ].copy()

    if available.empty:
        return None

    sleeve_candidates = _filter_for_sleeve(
        available,
        sleeve,
    )

    if sleeve_candidates.empty:
        return None

    sleeve_candidates["selection_rank"] = (
        sleeve_candidates.apply(
            lambda row: calculate_candidate_rank(
                row,
                strategy,
            ),
            axis=1,
        )
    )

    # Momentum portfolios try to avoid repeated categories.
    if strategy == "Momentum":
        unique_category_candidates = (
            sleeve_candidates[
                ~sleeve_candidates["category"].isin(
                    used_categories
                )
            ]
        )

        if not unique_category_candidates.empty:
            sleeve_candidates = (
                unique_category_candidates
            )

    sleeve_candidates = (
        sleeve_candidates.sort_values(
            by=[
                "selection_rank",
                "total_score",
                "ticker",
            ],
            ascending=[
                False,
                False,
                True,
            ],
            na_position="last",
        )
    )

    if sleeve_candidates.empty:
        return None

    selected = (
        sleeve_candidates.iloc[0]
        .to_dict()
    )

    selected["sleeve"] = sleeve.name
    selected["target_weight"] = sleeve.weight

    return selected


# ============================================================
# FALLBACK SELECTION
# ============================================================

def _select_fallback_candidate(
    candidates: pd.DataFrame,
    strategy: str,
    sleeve: PortfolioSleeve,
    used_tickers: set[str],
    used_categories: set[str],
) -> dict[str, Any] | None:
    """
    Select an unused ETF when a requested sleeve has no exact match.
    """

    available = candidates[
        ~candidates["ticker"].isin(
            used_tickers
        )
    ].copy()

    if available.empty:
        return None

    available["selection_rank"] = (
        available.apply(
            lambda row: calculate_candidate_rank(
                row,
                strategy,
            ),
            axis=1,
        )
    )

    unique_categories = available[
        ~available["category"].isin(
            used_categories
        )
    ]

    if not unique_categories.empty:
        available = unique_categories

    available = available.sort_values(
        by=[
            "selection_rank",
            "total_score",
            "ticker",
        ],
        ascending=[
            False,
            False,
            True,
        ],
        na_position="last",
    )

    if available.empty:
        return None

    selected = (
        available.iloc[0]
        .to_dict()
    )

    selected["sleeve"] = (
        f"{sleeve.name} Substitute"
    )

    selected["target_weight"] = (
        sleeve.weight
    )

    return selected


# ============================================================
# NORMALIZE WEIGHTS
# ============================================================

def normalize_weights(
    selections: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Normalize portfolio weights so they total exactly 100%.
    """

    if not selections:
        return []

    total_weight = sum(
        _safe_float(
            item.get("target_weight"),
            0.0,
        ) or 0.0
        for item in selections
    )

    if total_weight <= 0:
        equal_weight = 100.0 / len(
            selections
        )

        for item in selections:
            item["target_weight"] = (
                equal_weight
            )

    else:
        factor = 100.0 / total_weight

        for item in selections:
            current_weight = (
                _safe_float(
                    item.get(
                        "target_weight"
                    ),
                    0.0,
                )
                or 0.0
            )

            item["target_weight"] = (
                current_weight * factor
            )

    rounded_weights = [
        round(
            _safe_float(
                item.get("target_weight"),
                0.0,
            ) or 0.0,
            2,
        )
        for item in selections
    ]

    difference = round(
        100.0 - sum(rounded_weights),
        2,
    )

    if rounded_weights:
        rounded_weights[0] = round(
            rounded_weights[0] + difference,
            2,
        )

    for item, weight in zip(
        selections,
        rounded_weights,
    ):
        item["target_weight"] = weight

    return selections


# ============================================================
# ALLOCATION CALCULATIONS
# ============================================================

def add_investment_allocations(
    selections: list[dict[str, Any]],
    investment_amount: float | None,
) -> list[dict[str, Any]]:
    """
    Add dollar allocations and estimated whole-share quantities.
    """

    amount = _safe_float(
        investment_amount
    )

    for item in selections:
        weight = (
            _safe_float(
                item.get("target_weight"),
                0.0,
            )
            or 0.0
        )

        price = _safe_float(
            item.get("price")
        )

        if amount is None or amount <= 0:
            item["target_amount"] = None
            item["estimated_shares"] = None
            item["estimated_cost"] = None
            item["unallocated_cash"] = None
            continue

        target_amount = (
            amount * weight / 100.0
        )

        item["target_amount"] = round(
            target_amount,
            2,
        )

        if price is None or price <= 0:
            item["estimated_shares"] = None
            item["estimated_cost"] = None
            item["unallocated_cash"] = None
            continue

        estimated_shares = int(
            target_amount // price
        )

        estimated_cost = (
            estimated_shares * price
        )

        unallocated_cash = (
            target_amount
            - estimated_cost
        )

        item["estimated_shares"] = (
            estimated_shares
        )

        item["estimated_cost"] = round(
            estimated_cost,
            2,
        )

        item["unallocated_cash"] = round(
            unallocated_cash,
            2,
        )

    return selections


# ============================================================
# PORTFOLIO SUMMARY
# ============================================================

def calculate_portfolio_summary(
    holdings: list[dict[str, Any]],
    strategy: str,
    investment_amount: float | None,
) -> dict[str, Any]:
    """
    Calculate portfolio-level summary statistics.
    """

    if not holdings:
        return {
            "strategy": strategy,
            "holding_count": 0,
            "portfolio_score": None,
            "weighted_yield": None,
            "weighted_expense_ratio": None,
            "equity_weight": 0.0,
            "fixed_income_weight": 0.0,
            "international_weight": 0.0,
            "investment_amount": investment_amount,
        }

    portfolio_score = 0.0
    weighted_yield = 0.0
    weighted_expense = 0.0

    yield_weight = 0.0
    expense_weight = 0.0

    equity_weight = 0.0
    fixed_income_weight = 0.0
    international_weight = 0.0

    for item in holdings:
        weight = (
            _safe_float(
                item.get("target_weight"),
                0.0,
            )
            or 0.0
        )

        weight_fraction = (
            weight / 100.0
        )

        score = _safe_float(
            item.get("total_score")
        )

        dividend_yield = _safe_float(
            item.get("dividend_yield")
        )

        expense_ratio = _safe_float(
            item.get("expense_ratio")
        )

        asset_class = _safe_text(
            item.get("asset_class")
        )

        category = _safe_text(
            item.get("category")
        )

        if score is not None:
            portfolio_score += (
                score * weight_fraction
            )

        if dividend_yield is not None:
            weighted_yield += (
                dividend_yield
                * weight_fraction
            )

            yield_weight += (
                weight_fraction
            )

        if expense_ratio is not None:
            weighted_expense += (
                expense_ratio
                * weight_fraction
            )

            expense_weight += (
                weight_fraction
            )

        if asset_class == "Equity":
            equity_weight += weight

        if asset_class == "Fixed Income":
            fixed_income_weight += weight

        if category == "International":
            international_weight += weight

    if yield_weight > 0:
        weighted_yield = (
            weighted_yield / yield_weight
        )
    else:
        weighted_yield = None

    if expense_weight > 0:
        weighted_expense = (
            weighted_expense / expense_weight
        )
    else:
        weighted_expense = None

    total_estimated_cost = sum(
        _safe_float(
            item.get("estimated_cost"),
            0.0,
        ) or 0.0
        for item in holdings
    )

    amount = _safe_float(
        investment_amount
    )

    remaining_cash = None

    if amount is not None and amount > 0:
        remaining_cash = max(
            amount - total_estimated_cost,
            0.0,
        )

    return {
        "strategy": strategy,
        "description": (
            STRATEGY_DESCRIPTIONS.get(
                strategy,
                "",
            )
        ),
        "holding_count": len(
            holdings
        ),
        "portfolio_score": round(
            portfolio_score,
            1,
        ),
        "weighted_yield": (
            round(
                weighted_yield,
                6,
            )
            if weighted_yield is not None
            else None
        ),
        "weighted_expense_ratio": (
            round(
                weighted_expense,
                4,
            )
            if weighted_expense is not None
            else None
        ),
        "equity_weight": round(
            equity_weight,
            2,
        ),
        "fixed_income_weight": round(
            fixed_income_weight,
            2,
        ),
        "international_weight": round(
            international_weight,
            2,
        ),
        "investment_amount": amount,
        "estimated_invested": round(
            total_estimated_cost,
            2,
        ),
        "estimated_cash": (
            round(
                remaining_cash,
                2,
            )
            if remaining_cash is not None
            else None
        ),
    }


# ============================================================
# GENERATE PORTFOLIO
# ============================================================

def generate_portfolio(
    strategy: str = "Balanced",
    investment_amount: float | None = None,
    exclude_bearish: bool = False,
) -> dict[str, Any]:
    """
    Generate an ETFTrends model portfolio.

    Parameters
    ----------
    strategy:
        Balanced, Growth, Income, Conservative, or Momentum.

    investment_amount:
        Optional dollar amount used to estimate allocations and
        whole-share quantities.

    exclude_bearish:
        If True, bearish ETFs are removed before selection.

    Returns
    -------
    Dictionary containing:

        strategy
        description
        holdings
        summary
        warnings
    """

    if strategy not in STRATEGY_SLEEVES:
        raise ValueError(
            f"Unknown portfolio strategy: {strategy}"
        )

    candidates = load_portfolio_candidates()

    if candidates.empty:
        raise RuntimeError(
            "No ETF scan data is available. "
            "Run the ETFTrends scanner first."
        )

    warnings: list[str] = []

    candidates = candidates[
        candidates["total_score"].notna()
    ].copy()

    if exclude_bearish:
        candidates = candidates[
            candidates["trend_state"]
            != "Bearish"
        ].copy()

    if candidates.empty:
        raise RuntimeError(
            "No ETF candidates remain after filtering."
        )

    sleeves = STRATEGY_SLEEVES[
        strategy
    ]

    selections: list[
        dict[str, Any]
    ] = []

    used_tickers: set[str] = set()
    used_categories: set[str] = set()

    for sleeve in sleeves:
        selected = _select_best_candidate(
            candidates=candidates,
            sleeve=sleeve,
            strategy=strategy,
            used_tickers=used_tickers,
            used_categories=used_categories,
        )

        if selected is None:
            selected = (
                _select_fallback_candidate(
                    candidates=candidates,
                    strategy=strategy,
                    sleeve=sleeve,
                    used_tickers=used_tickers,
                    used_categories=used_categories,
                )
            )

            if selected is not None:
                warnings.append(
                    f"No exact candidate was available for "
                    f"{sleeve.name}; ETFTrends used "
                    f"{selected['ticker']} as a substitute."
                )

        if selected is None:
            warnings.append(
                f"ETFTrends could not fill the "
                f"{sleeve.name} sleeve."
            )
            continue

        ticker = _safe_text(
            selected.get("ticker")
        )

        category = _safe_text(
            selected.get("category")
        )

        used_tickers.add(
            ticker
        )

        if category:
            used_categories.add(
                category
            )

        selections.append(
            selected
        )

    selections = normalize_weights(
        selections
    )

    selections = add_investment_allocations(
        selections,
        investment_amount,
    )

    summary = calculate_portfolio_summary(
        holdings=selections,
        strategy=strategy,
        investment_amount=investment_amount,
    )

    return {
        "strategy": strategy,
        "description": (
            STRATEGY_DESCRIPTIONS[
                strategy
            ]
        ),
        "holdings": selections,
        "summary": summary,
        "warnings": warnings,
        "generated_from": (
            "Latest ETFTrends SQLite scan"
        ),
        "disclaimer": (
            "This is a model portfolio generated from ETFTrends "
            "scores and predefined allocation rules. It is not "
            "personalized investment advice."
        ),
    }


# ============================================================
# CONVERT TO DATAFRAME
# ============================================================

def portfolio_to_dataframe(
    portfolio: dict[str, Any],
) -> pd.DataFrame:
    """
    Convert generated portfolio holdings to a display DataFrame.
    """

    holdings = portfolio.get(
        "holdings",
        [],
    )

    if not holdings:
        return pd.DataFrame()

    columns = [
        "sleeve",
        "ticker",
        "fund_name",
        "category",
        "asset_class",
        "trend_state",
        "total_score",
        "target_weight",
        "price",
        "expense_ratio",
        "dividend_yield",
        "target_amount",
        "estimated_shares",
        "estimated_cost",
        "unallocated_cash",
    ]

    rows = []

    for holding in holdings:
        rows.append(
            {
                column: holding.get(
                    column
                )
                for column in columns
            }
        )

    return pd.DataFrame(
        rows
    )


# ============================================================
# MODULE TEST
# ============================================================

if __name__ == "__main__":
    print()
    print("ETFTrends Portfolio Engine Test")
    print("=" * 72)

    for strategy_name in STRATEGY_NAMES:
        print()
        print(strategy_name)
        print("-" * 72)

        portfolio = generate_portfolio(
            strategy=strategy_name,
            investment_amount=10_000,
            exclude_bearish=False,
        )

        portfolio_df = (
            portfolio_to_dataframe(
                portfolio
            )
        )

        display_columns = [
            "sleeve",
            "ticker",
            "category",
            "trend_state",
            "total_score",
            "target_weight",
            "target_amount",
            "estimated_shares",
        ]

        print(
            portfolio_df[
                display_columns
            ].to_string(
                index=False
            )
        )

        print()

        summary = portfolio[
            "summary"
        ]

        print(
            f"Portfolio score: "
            f"{summary['portfolio_score']}"
        )

        print(
            f"Equity weight: "
            f"{summary['equity_weight']}%"
        )

        print(
            f"Fixed income: "
            f"{summary['fixed_income_weight']}%"
        )

        print(
            f"Estimated invested: "
            f"${summary['estimated_invested']:,.2f}"
        )

        print(
            f"Estimated cash: "
            f"${summary['estimated_cash']:,.2f}"
        )

        if portfolio["warnings"]:
            print()
            print("Warnings:")

            for warning in portfolio[
                "warnings"
            ]:
                print(
                    f"  - {warning}"
                )