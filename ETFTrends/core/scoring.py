"""
ETFTrends - ETF Scoring
=======================

ETF-specific 100-point scoring model.

Score components:

    Trend                 35 points
    Momentum              25 points
    Relative Performance  20 points
    ETF Quality           20 points
                         ----------
                         100 points

This module does NOT:
- call yfinance
- download market data
- write to SQLite
- determine the trend-state label

It receives calculated metrics from scanner.py / technicals.py
and returns normalized ETF scores.

ETF-specific profile data comes from core.etf_data.
"""

from __future__ import annotations

from typing import Any
import math


# ============================================================
# SCORE WEIGHTS
# ============================================================

TREND_MAX = 35.0
MOMENTUM_MAX = 25.0
PERFORMANCE_MAX = 20.0
QUALITY_MAX = 20.0

TOTAL_MAX = (
    TREND_MAX
    + MOMENTUM_MAX
    + PERFORMANCE_MAX
    + QUALITY_MAX
)


# ============================================================
# HELPERS
# ============================================================

def _safe_float(
    value: Any,
    default: float | None = None,
) -> float | None:
    """
    Safely convert a value to float.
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


def _clamp(
    value: float,
    minimum: float,
    maximum: float,
) -> float:
    """
    Clamp a number between minimum and maximum.
    """

    return max(
        minimum,
        min(value, maximum),
    )


def _round_score(
    value: float,
) -> float:
    """
    Standard ETFTrends score rounding.
    """

    return round(
        float(value),
        1,
    )


# ============================================================
# TREND SCORE
# ============================================================

def calculate_trend_score(
    price: float | None,
    sma_50: float | None,
    sma_200: float | None,
) -> float:
    """
    Calculate trend score out of 35.

    Components:

        Price vs 200 DMA       15
        Price vs 50 DMA        10
        50 DMA vs 200 DMA      10
                              ----
                               35

    Strongest configuration:

        price > SMA50 > SMA200
    """

    price = _safe_float(price)
    sma_50 = _safe_float(sma_50)
    sma_200 = _safe_float(sma_200)

    if (
        price is None
        or sma_50 is None
        or sma_200 is None
        or price <= 0
        or sma_50 <= 0
        or sma_200 <= 0
    ):
        return 0.0

    score = 0.0

    # --------------------------------------------------------
    # PRICE VS 200-DAY MA
    # Maximum: 15
    # --------------------------------------------------------

    pct_vs_200 = (
        (price / sma_200) - 1
    ) * 100

    if pct_vs_200 >= 10:
        score += 15

    elif pct_vs_200 >= 5:
        score += 13

    elif pct_vs_200 >= 0:
        score += 11

    elif pct_vs_200 >= -5:
        score += 6

    elif pct_vs_200 >= -10:
        score += 3

    # --------------------------------------------------------
    # PRICE VS 50-DAY MA
    # Maximum: 10
    # --------------------------------------------------------

    pct_vs_50 = (
        (price / sma_50) - 1
    ) * 100

    if pct_vs_50 >= 5:
        score += 10

    elif pct_vs_50 >= 2:
        score += 9

    elif pct_vs_50 >= 0:
        score += 8

    elif pct_vs_50 >= -2:
        score += 5

    elif pct_vs_50 >= -5:
        score += 2

    # --------------------------------------------------------
    # 50-DAY VS 200-DAY MA
    # Maximum: 10
    # --------------------------------------------------------

    ma_spread = (
        (sma_50 / sma_200) - 1
    ) * 100

    if ma_spread >= 5:
        score += 10

    elif ma_spread >= 2:
        score += 9

    elif ma_spread >= 0:
        score += 8

    elif ma_spread >= -2:
        score += 4

    elif ma_spread >= -5:
        score += 2

    return _round_score(
        _clamp(
            score,
            0,
            TREND_MAX,
        )
    )


# ============================================================
# MOMENTUM SCORE
# ============================================================

def calculate_momentum_score(
    rsi: float | None,
    macd: float | None,
    macd_signal: float | None,
    return_1m: float | None,
) -> float:
    """
    Calculate momentum score out of 25.

    Components:

        RSI                 10
        MACD                 8
        1-month momentum     7
                           ---
                            25

    Return values are expected as decimals:

        0.05  = +5%
        -0.05 = -5%
    """

    score = 0.0

    rsi = _safe_float(rsi)
    macd = _safe_float(macd)
    macd_signal = _safe_float(
        macd_signal
    )
    return_1m = _safe_float(
        return_1m
    )

    # --------------------------------------------------------
    # RSI
    # Maximum: 10
    # --------------------------------------------------------
    #
    # Favor healthy positive momentum rather than simply
    # rewarding the highest possible RSI.
    # --------------------------------------------------------

    if rsi is not None:

        if 50 <= rsi <= 65:
            score += 10

        elif 45 <= rsi < 50:
            score += 8

        elif 65 < rsi <= 70:
            score += 8

        elif 40 <= rsi < 45:
            score += 5

        elif 70 < rsi <= 75:
            score += 5

        elif 30 <= rsi < 40:
            score += 2

        elif 75 < rsi <= 80:
            score += 2

    # --------------------------------------------------------
    # MACD
    # Maximum: 8
    # --------------------------------------------------------

    if (
        macd is not None
        and macd_signal is not None
    ):

        if macd > macd_signal:

            score += 8

        elif math.isclose(
            macd,
            macd_signal,
            rel_tol=0.05,
            abs_tol=0.01,
        ):

            score += 4

    # --------------------------------------------------------
    # 1-MONTH RETURN
    # Maximum: 7
    # --------------------------------------------------------

    if return_1m is not None:

        return_pct = (
            return_1m * 100
        )

        if return_pct >= 8:
            score += 7

        elif return_pct >= 5:
            score += 6

        elif return_pct >= 2:
            score += 5

        elif return_pct >= 0:
            score += 4

        elif return_pct >= -3:
            score += 2

        elif return_pct >= -5:
            score += 1

    return _round_score(
        _clamp(
            score,
            0,
            MOMENTUM_MAX,
        )
    )


# ============================================================
# RELATIVE PERFORMANCE SCORE
# ============================================================

def calculate_performance_score(
    return_3m: float | None,
    return_6m: float | None,
    return_1y: float | None,
) -> float:
    """
    Calculate performance score out of 20.

    Components:

        3-month return       5
        6-month return       7
        1-year return        8
                           ---
                            20

    Returns should be supplied as decimals.

    Example:

        0.12 = +12%
    """

    score = 0.0

    return_3m = _safe_float(
        return_3m
    )
    return_6m = _safe_float(
        return_6m
    )
    return_1y = _safe_float(
        return_1y
    )

    # --------------------------------------------------------
    # 3 MONTHS
    # Maximum: 5
    # --------------------------------------------------------

    if return_3m is not None:

        pct = return_3m * 100

        if pct >= 10:
            score += 5

        elif pct >= 6:
            score += 4

        elif pct >= 2:
            score += 3

        elif pct >= 0:
            score += 2

        elif pct >= -5:
            score += 1

    # --------------------------------------------------------
    # 6 MONTHS
    # Maximum: 7
    # --------------------------------------------------------

    if return_6m is not None:

        pct = return_6m * 100

        if pct >= 15:
            score += 7

        elif pct >= 10:
            score += 6

        elif pct >= 5:
            score += 5

        elif pct >= 0:
            score += 3

        elif pct >= -5:
            score += 1

    # --------------------------------------------------------
    # 1 YEAR
    # Maximum: 8
    # --------------------------------------------------------

    if return_1y is not None:

        pct = return_1y * 100

        if pct >= 20:
            score += 8

        elif pct >= 15:
            score += 7

        elif pct >= 10:
            score += 6

        elif pct >= 5:
            score += 5

        elif pct >= 0:
            score += 3

        elif pct >= -10:
            score += 1

    return _round_score(
        _clamp(
            score,
            0,
            PERFORMANCE_MAX,
        )
    )


# ============================================================
# ETF QUALITY SCORE
# ============================================================

def calculate_quality_score(
    expense_ratio: float | None,
    total_assets: float | None,
    average_volume: float | None,
) -> float:
    """
    Calculate ETF quality score out of 20.

    Components:

        Expense ratio        8
        Assets               6
        Average volume       6
                           ---
                            20

    IMPORTANT:

    Based on the ETF data returned by our current
    etf_data.py test, expense_ratio is already expressed
    in percentage points:

        SPY  -> 0.0945
        QQQ  -> 0.18
        SCHD -> 0.06
        BND  -> 0.03

    Therefore, DO NOT multiply expense_ratio by 100 here.
    """

    score = 0.0

    expense_ratio = _safe_float(
        expense_ratio
    )

    total_assets = _safe_float(
        total_assets
    )

    average_volume = _safe_float(
        average_volume
    )

    # --------------------------------------------------------
    # EXPENSE RATIO
    # Maximum: 8
    # --------------------------------------------------------

    if expense_ratio is not None:

        if expense_ratio <= 0.05:
            score += 8

        elif expense_ratio <= 0.10:
            score += 7

        elif expense_ratio <= 0.20:
            score += 6

        elif expense_ratio <= 0.35:
            score += 4

        elif expense_ratio <= 0.50:
            score += 2

        elif expense_ratio <= 0.75:
            score += 1

    # --------------------------------------------------------
    # TOTAL ASSETS
    # Maximum: 6
    # --------------------------------------------------------

    if total_assets is not None:

        if total_assets >= 50_000_000_000:
            score += 6

        elif total_assets >= 10_000_000_000:
            score += 5

        elif total_assets >= 5_000_000_000:
            score += 4

        elif total_assets >= 1_000_000_000:
            score += 3

        elif total_assets >= 500_000_000:
            score += 2

        elif total_assets >= 100_000_000:
            score += 1

    # --------------------------------------------------------
    # AVERAGE DAILY VOLUME
    # Maximum: 6
    # --------------------------------------------------------

    if average_volume is not None:

        if average_volume >= 10_000_000:
            score += 6

        elif average_volume >= 5_000_000:
            score += 5

        elif average_volume >= 1_000_000:
            score += 4

        elif average_volume >= 500_000:
            score += 3

        elif average_volume >= 100_000:
            score += 2

        elif average_volume >= 50_000:
            score += 1

    return _round_score(
        _clamp(
            score,
            0,
            QUALITY_MAX,
        )
    )


# ============================================================
# TOTAL ETF SCORE
# ============================================================

def calculate_etf_score(
    *,
    price: float | None,
    sma_50: float | None,
    sma_200: float | None,
    rsi: float | None,
    macd: float | None,
    macd_signal: float | None,
    return_1m: float | None,
    return_3m: float | None,
    return_6m: float | None,
    return_1y: float | None,
    expense_ratio: float | None,
    total_assets: float | None,
    average_volume: float | None,
) -> dict:
    """
    Calculate the complete ETFTrends score.

    Returns both component scores and the overall score.
    """

    trend_score = calculate_trend_score(
        price=price,
        sma_50=sma_50,
        sma_200=sma_200,
    )

    momentum_score = (
        calculate_momentum_score(
            rsi=rsi,
            macd=macd,
            macd_signal=macd_signal,
            return_1m=return_1m,
        )
    )

    performance_score = (
        calculate_performance_score(
            return_3m=return_3m,
            return_6m=return_6m,
            return_1y=return_1y,
        )
    )

    quality_score = (
        calculate_quality_score(
            expense_ratio=expense_ratio,
            total_assets=total_assets,
            average_volume=average_volume,
        )
    )

    total_score = (
        trend_score
        + momentum_score
        + performance_score
        + quality_score
    )

    total_score = _round_score(
        _clamp(
            total_score,
            0,
            TOTAL_MAX,
        )
    )

    return {
        "trend_score": trend_score,
        "momentum_score": (
            momentum_score
        ),
        "performance_score": (
            performance_score
        ),
        "quality_score": (
            quality_score
        ),
        "total_score": total_score,
    }


# ============================================================
# SCORE RATING
# ============================================================

def get_score_rating(
    total_score: float | None,
) -> str:
    """
    Convert an ETF score into a simple rating.

    The rating is separate from trend_state.py.

    trend_state.py describes price/trend condition.

    This function describes the overall ETFTrends score.
    """

    score = _safe_float(
        total_score,
        0.0,
    )

    if score >= 85:
        return "Excellent"

    if score >= 75:
        return "Strong"

    if score >= 65:
        return "Good"

    if score >= 50:
        return "Neutral"

    if score >= 35:
        return "Weak"

    return "Poor"


# ============================================================
# SCORE SUMMARY
# ============================================================

def build_score_summary(
    scores: dict,
) -> dict:
    """
    Build a display-friendly score summary.
    """

    total_score = _safe_float(
        scores.get("total_score"),
        0.0,
    )

    return {
        **scores,
        "rating": get_score_rating(
            total_score
        ),
        "max_score": TOTAL_MAX,
    }


# ============================================================
# MODULE TEST
# ============================================================

if __name__ == "__main__":

    print()
    print("ETFTrends Scoring Test")
    print("=" * 60)

    # --------------------------------------------------------
    # Example 1: Strong ETF
    # --------------------------------------------------------

    strong = calculate_etf_score(
        price=110,
        sma_50=104,
        sma_200=98,
        rsi=58,
        macd=2.5,
        macd_signal=1.8,
        return_1m=0.05,
        return_3m=0.10,
        return_6m=0.15,
        return_1y=0.22,
        expense_ratio=0.03,
        total_assets=75_000_000_000,
        average_volume=12_000_000,
    )

    print()
    print("Strong ETF")
    print("-" * 60)

    for key, value in build_score_summary(
        strong
    ).items():

        print(
            f"{key:25} {value}"
        )

    # --------------------------------------------------------
    # Example 2: Neutral ETF
    # --------------------------------------------------------

    neutral = calculate_etf_score(
        price=100,
        sma_50=101,
        sma_200=99,
        rsi=47,
        macd=0.5,
        macd_signal=0.6,
        return_1m=-0.01,
        return_3m=0.02,
        return_6m=0.04,
        return_1y=0.07,
        expense_ratio=0.18,
        total_assets=8_000_000_000,
        average_volume=750_000,
    )

    print()
    print("Neutral ETF")
    print("-" * 60)

    for key, value in build_score_summary(
        neutral
    ).items():

        print(
            f"{key:25} {value}"
        )

    # --------------------------------------------------------
    # Example 3: Weak ETF
    # --------------------------------------------------------

    weak = calculate_etf_score(
        price=85,
        sma_50=92,
        sma_200=100,
        rsi=35,
        macd=-2.0,
        macd_signal=-1.0,
        return_1m=-0.06,
        return_3m=-0.08,
        return_6m=-0.10,
        return_1y=-0.15,
        expense_ratio=0.75,
        total_assets=150_000_000,
        average_volume=75_000,
    )

    print()
    print("Weak ETF")
    print("-" * 60)

    for key, value in build_score_summary(
        weak
    ).items():

        print(
            f"{key:25} {value}"
        )