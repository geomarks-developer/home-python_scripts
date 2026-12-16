"""
ETFTrends Turnaround Opportunities Dashboard

This page identifies ETFs trading substantially below their 52-week highs
and ranks them according to evidence of a possible turnaround.

Required project module:
    core/turnaround_screener.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

from core.turnaround_screener import screen_turnaround_etfs
from core.universe import get_etf_tickers


# ---------------------------------------------------------------------------
# PAGE CONFIGURATION
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Turnaround Opportunities | ETFTrends",
    page_icon="🔄",
    layout="wide",
)


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATABASE_CANDIDATES = [
    PROJECT_ROOT / "data" / "etftrends.db",
    PROJECT_ROOT / "data" / "etf_trends.db",
    PROJECT_ROOT / "etftrends.db",
    PROJECT_ROOT / "etf_trends.db",
    PROJECT_ROOT / "data" / "etfs.db",
]

STATUS_COLORS = {
    "Confirmed Turnaround": "#15803d",
    "Improving": "#22c55e",
    "Early Turnaround": "#eab308",
    "Deep Value - Unconfirmed": "#f97316",
    "Still Falling": "#dc2626",
}

STATUS_ORDER = [
    "Confirmed Turnaround",
    "Improving",
    "Early Turnaround",
    "Deep Value - Unconfirmed",
    "Still Falling",
]


# ---------------------------------------------------------------------------
# PAGE STYLING
# ---------------------------------------------------------------------------

st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
    }

    .turnaround-subtitle {
        color: #64748b;
        font-size: 1rem;
        margin-top: -0.65rem;
        margin-bottom: 1.25rem;
    }

    .information-box {
        background: rgba(59, 130, 246, 0.08);
        border: 1px solid rgba(59, 130, 246, 0.25);
        border-radius: 0.65rem;
        padding: 0.9rem 1rem;
        margin: 0.5rem 0 1rem 0;
    }

    .status-legend {
        display: flex;
        flex-wrap: wrap;
        gap: 0.6rem;
        margin: 0.5rem 0 1rem 0;
    }

    .status-pill {
        color: white;
        border-radius: 1rem;
        font-size: 0.78rem;
        font-weight: 600;
        padding: 0.25rem 0.65rem;
    }

    .disclaimer {
        color: #64748b;
        font-size: 0.82rem;
        margin-top: 1.5rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# DATABASE HELPERS
# ---------------------------------------------------------------------------

def find_database() -> Path | None:
    """
    Find the first known ETFTrends database location.
    """
    for candidate in DATABASE_CANDIDATES:
        if candidate.exists():
            return candidate

    return None


def quote_identifier(identifier: str) -> str:
    """
    Safely quote a SQLite table or column identifier.
    """
    return '"' + identifier.replace('"', '""') + '"'


def find_ticker_source(
    database_path: Path,
) -> tuple[str, str] | None:
    """
    Search the SQLite schema for a likely ETF ticker column.

    Returns:
        A tuple containing table name and ticker-column name.
    """
    preferred_tables = [
        "etfs",
        "etf_universe",
        "universe",
        "funds",
        "symbols",
        "tickers",
        "watchlist",
        "scan_results",
    ]

    preferred_columns = [
        "ticker",
        "symbol",
        "etf_ticker",
        "etf_symbol",
    ]

    with sqlite3.connect(database_path) as connection:
        table_rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        tables = [row[0] for row in table_rows]

        ordered_tables = [
            table
            for table in preferred_tables
            if table in tables
        ]

        ordered_tables.extend(
            table
            for table in tables
            if table not in ordered_tables
        )

        for table_name in ordered_tables:
            quoted_table = quote_identifier(table_name)

            column_rows = connection.execute(
                f"PRAGMA table_info({quoted_table})"
            ).fetchall()

            columns = [row[1] for row in column_rows]
            lower_column_map = {
                column.lower(): column
                for column in columns
            }

            for preferred_column in preferred_columns:
                if preferred_column in lower_column_map:
                    return (
                        table_name,
                        lower_column_map[preferred_column],
                    )

    return None


def load_tickers_from_database(
    database_path: Path,
    table_name: str,
    ticker_column: str,
) -> list[str]:
    """
    Load unique ticker symbols from the selected SQLite table.
    """
    quoted_table = quote_identifier(table_name)
    quoted_column = quote_identifier(ticker_column)

    query = f"""
        SELECT DISTINCT {quoted_column}
        FROM {quoted_table}
        WHERE {quoted_column} IS NOT NULL
          AND TRIM(CAST({quoted_column} AS TEXT)) <> ''
        ORDER BY {quoted_column}
    """

    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(query).fetchall()

    tickers = []
    seen = set()

    for row in rows:
        ticker = str(row[0]).strip().upper()

        if not ticker or ticker in seen:
            continue

        tickers.append(ticker)
        seen.add(ticker)

    return tickers


@st.cache_data(show_spinner=False)
def get_etf_universe(
    database_path_string: str | None,
) -> tuple[list[str], str]:
    """
    Return the ETF universe and a description of its source.
    """
    if database_path_string:
        database_path = Path(database_path_string)
        ticker_source = find_ticker_source(database_path)

        if ticker_source:
            table_name, ticker_column = ticker_source

            tickers = load_tickers_from_database(
                database_path=database_path,
                table_name=table_name,
                ticker_column=ticker_column,
            )

            if tickers:
                source_description = (
                    f"{database_path.name} "
                    f"→ {table_name}.{ticker_column}"
                )

                return tickers, source_description

    return FALLBACK_TICKERS, "Built-in fallback ETF list"


# ---------------------------------------------------------------------------
# SCAN AND DISPLAY HELPERS
# ---------------------------------------------------------------------------

@st.cache_data(ttl=1800, show_spinner=False)
def run_turnaround_scan(
    tickers: tuple[str, ...],
    minimum_drawdown_pct: float,
) -> pd.DataFrame:
    """
    Run and cache the turnaround scan for 30 minutes.
    """
    return screen_turnaround_etfs(
        tickers=list(tickers),
        minimum_drawdown_pct=minimum_drawdown_pct,
        period="2y",
    )


def apply_filters(
    results: pd.DataFrame,
    selected_statuses: list[str],
    minimum_score: float,
    maximum_rsi: float,
    require_above_ma20: bool,
    require_above_ma50: bool,
    require_above_ma200: bool,
) -> pd.DataFrame:
    """
    Apply dashboard filters to scan results.
    """
    filtered = results.copy()

    if selected_statuses:
        filtered = filtered[
            filtered["turnaround_status"].isin(selected_statuses)
        ]

    filtered = filtered[
        filtered["opportunity_score"] >= minimum_score
    ]

    filtered = filtered[
        filtered["rsi14"].fillna(100) <= maximum_rsi
    ]

    if require_above_ma20:
        filtered = filtered[filtered["above_ma20"]]

    if require_above_ma50:
        filtered = filtered[filtered["above_ma50"]]

    if require_above_ma200:
        filtered = filtered[filtered["above_ma200"]]

    return filtered.reset_index(drop=True)


def format_status_label(status: str) -> str:
    """
    Add a simple visual marker to the status label.
    """
    markers = {
        "Confirmed Turnaround": "● Confirmed Turnaround",
        "Improving": "● Improving",
        "Early Turnaround": "● Early Turnaround",
        "Deep Value - Unconfirmed": "● Deep Value - Unconfirmed",
        "Still Falling": "● Still Falling",
    }

    return markers.get(status, status)


def build_display_dataframe(
    filtered_results: pd.DataFrame,
) -> pd.DataFrame:
    """
    Select and rename columns for the main dashboard table.
    """
    display_df = filtered_results[
        [
            "ticker",
            "current_price",
            "high_52_week",
            "drawdown_pct",
            "recovery_required_pct",
            "return_1m_pct",
            "return_3m_pct",
            "rsi14",
            "distance_from_ma20_pct",
            "distance_from_ma50_pct",
            "distance_from_ma200_pct",
            "turnaround_status",
            "opportunity_score",
            "as_of_date",
        ]
    ].copy()

    display_df["turnaround_status"] = display_df[
        "turnaround_status"
    ].apply(format_status_label)

    display_df = display_df.rename(
        columns={
            "ticker": "Ticker",
            "current_price": "Price",
            "high_52_week": "52W High",
            "drawdown_pct": "Below High",
            "recovery_required_pct": "Recovery Needed",
            "return_1m_pct": "1M Return",
            "return_3m_pct": "3M Return",
            "rsi14": "RSI",
            "distance_from_ma20_pct": "vs 20D MA",
            "distance_from_ma50_pct": "vs 50D MA",
            "distance_from_ma200_pct": "vs 200D MA",
            "turnaround_status": "Status",
            "opportunity_score": "Score",
            "as_of_date": "As Of",
        }
    )

    return display_df


def render_status_legend() -> None:
    """
    Render the turnaround-status color legend.
    """
    pills = []

    for status in STATUS_ORDER:
        color = STATUS_COLORS[status]

        pills.append(
            (
                f'<span class="status-pill" '
                f'style="background:{color};">'
                f"{status}</span>"
            )
        )

    st.markdown(
        '<div class="status-legend">'
        + "".join(pills)
        + "</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# PAGE HEADER
# ---------------------------------------------------------------------------

st.title("🔄 Turnaround Opportunities")

st.markdown(
    """
    <div class="turnaround-subtitle">
        ETFs trading substantially below their 52-week highs, ranked by
        evidence of improving price momentum.
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="information-box">
        A large drawdown identifies a possible value opportunity, but it does
        not confirm a reversal. The e opportunity score combines drawdown,
        moving-average position, momentum, RSI direction, and volumeirmation. A higher score means more turnaround evidence is
        present.
    </div>
    """,
    unsafe_allow_html=True,
)

render_status_legend()


# ---------------------------------------------------------------------------
# LOAD ETF UNIVERSE
# ---------------------------------------------------------------------------

tickers = get_etf_tickers()
universe_source = "ETFTrends data/etfs.csv"


# ---------------------------------------------------------------------------
# SIDEBAR CONTROLS
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("Turnaround Filters")

    minimum_drawdown = st.slider(
        "Minimum decline from 52-week high",
        min_value=10,
        max_value=70,
        value=30,
        step=5,
        format="%d%%",
        help=(
            "An ETF must be at least this far below its 52-week high "
            "to enter the scan."
        ),
    )

    minimum_score = st.slider(
        "Minimum opportunity score",
        min_value=0,
        max_value=100,
        value=0,
        step=5,
    )

    maximum_rsi = st.slider(
        "Maximum RSI",
        min_value=20,
        max_value=100,
        value=100,
        step=5,
    )

    selected_statuses = st.multiselect(
        "Turnaround status",
        options=STATUS_ORDER,
        default=STATUS_ORDER,
    )

    st.subheader("Trend Requirements")

    require_above_ma20 = st.checkbox(
        "Price above 20-day MA",
        value=False,
    )

    require_above_ma50 = st.checkbox(
        "Price above 50-day MA",
        value=False,
    )

    require_above_ma200 = st.checkbox(
        "Price above 200-day MA",
        value=False,
    )

    st.divider()

    st.caption(f"ETF universe: {len(tickers):,} symbols")
    st.caption(f"Source: {universe_source}")

    scan_requested = st.button(
        "Run Turnaround Scan",
        type="primary",
        use_container_width=True,
    )

    if st.button(
        "Clear Cached Scan",
        use_container_width=True,
    ):
        run_turnaround_scan.clear()
        st.success("Cached scan cleared.")


# ---------------------------------------------------------------------------
# SESSION STATE
# ---------------------------------------------------------------------------

if "turnaround_scan_results" not in st.session_state:
    st.session_state.turnaround_scan_results = None

if "turnaround_scan_threshold" not in st.session_state:
    st.session_state.turnaround_scan_threshold = None


# ---------------------------------------------------------------------------
# RUN SCAN
# ---------------------------------------------------------------------------

if scan_requested:
    if not tickers:
        st.error(
            "No ETF tickers were found in the database or fallback list."
        )
        st.stop()

    progress_placeholder = st.empty()

    with st.spinner(
        f"Scanning {len(tickers):,} ETFs for turnaround opportunities..."
    ):
        progress_placeholder.info(
            "Downloading market history and calculating turnaround signals."
        )

        results = run_turnaround_scan(
            tickers=tuple(tickers),
            minimum_drawdown_pct=float(minimum_drawdown),
        )

        st.session_state.turnaround_scan_results = results
        st.session_state.turnaround_scan_threshold = minimum_drawdown

    progress_placeholder.empty()


# ---------------------------------------------------------------------------
# EMPTY INITIAL STATE
# ---------------------------------------------------------------------------

results = st.session_state.turnaround_scan_results

if results is None:
    st.info(
        "Set the filters in the sidebar and select "
        "**Run Turnaround Scan** to begin."
    )
    st.stop()


# ---------------------------------------------------------------------------
# EMPTY SCAN STATE
# ---------------------------------------------------------------------------

if results.empty:
    threshold = st.session_state.turnaround_scan_threshold

    st.warning(
        f"No ETFs were found at least {threshold}% below their "
        "52-week highs."
    )

    st.stop()


# ---------------------------------------------------------------------------
# APPLY DISPLAY FILTERS
# ---------------------------------------------------------------------------

filtered_results = apply_filters(
    results=results,
    selected_statuses=selected_statuses,
    minimum_score=float(minimum_score),
    maximum_rsi=float(maximum_rsi),
    require_above_ma20=require_above_ma20,
    require_above_ma50=require_above_ma50,
    require_above_ma200=require_above_ma200,
)


# ---------------------------------------------------------------------------
# SUMMARY METRICS
# ---------------------------------------------------------------------------

confirmed_count = int(
    results["turnaround_status"]
    .eq("Confirmed Turnaround")
    .sum()
)

improving_count = int(
    results["turnaround_status"]
    .isin(
        [
            "Improving",
            "Early Turnaround",
        ]
    )
    .sum()
)

still_falling_count = int(
    results["turnaround_status"]
    .eq("Still Falling")
    .sum()
)

highest_score = float(results["opportunity_score"].max())

metric_1, metric_2, metric_3, metric_4, metric_5 = st.columns(5)

metric_1.metric(
    "Deep Drawdowns",
    f"{len(results):,}",
    help="ETFs meeting the selected drawdown threshold.",
)

metric_2.metric(
    "Confirmed",
    f"{confirmed_count:,}",
)

metric_3.metric(
    "Early / Improving",
    f"{improving_count:,}",
)

metric_4.metric(
    "Still Falling",
    f"{still_falling_count:,}",
)

metric_5.metric(
    "Highest Score",
    f"{highest_score:.1f}",
)


# ---------------------------------------------------------------------------
# FILTER SUMMARY
# ---------------------------------------------------------------------------

st.caption(
    f"Showing {len(filtered_results):,} of {len(results):,} ETFs "
    f"from a universe of {len(tickers):,}. "
    f"Scan threshold: {st.session_state.turnaround_scan_threshold}%."
)

if filtered_results.empty:
    st.warning(
        "The scan found qualifying ETFs, but none match the current "
        "display filters. Try reducing the minimum score or removing a "
        "moving-average requirement."
    )
    st.stop()


# ---------------------------------------------------------------------------
# CHARTS
# ---------------------------------------------------------------------------

st.subheader("Opportunity Overview")

chart_left, chart_right = st.columns(2)

with chart_left:
    st.markdown("#### Opportunity Score")

    score_chart = (
        filtered_results[
            [
                "ticker",
                "opportunity_score",
            ]
        ]
        .sort_values(
            "opportunity_score",
            ascending=True,
        )
        .set_index("ticker")
    )

    st.bar_chart(
        score_chart,
        horizontal=True,
        color="#2563eb",
        height=max(300, min(len(score_chart) * 32, 650)),
    )

with chart_right:
    st.markdown("#### Distance Below 52-Week High")

    drawdown_chart = (
        filtered_results[
            [
                "ticker",
                "drawdown_pct",
            ]
        ]
        .sort_values(
            "drawdown_pct",
            ascending=False,
        )
        .set_index("ticker")
    )

    st.bar_chart(
        drawdown_chart,
        horizontal=True,
        color="#f97316",
        height=max(300, min(len(drawdown_chart) * 32, 650)),
    )


# ---------------------------------------------------------------------------
# MAIN RESULTS TABLE
# ---------------------------------------------------------------------------

st.subheader("ETF Screening Results")

display_df = build_display_dataframe(filtered_results)

st.dataframe(
    display_df,
    width="stretch",
    hide_index=True,
    column_order=[
        "Ticker",
        "Score",
        "Status",
        "Price",
        "52W High",
        "Below High",
        "Recovery Needed",
        "1M Return",
        "3M Return",
        "RSI",
        "vs 20D MA",
        "vs 50D MA",
        "vs 200D MA",
        "As Of",
    ],
    column_config={
        "Ticker": st.column_config.TextColumn(
            "Ticker",
            width="small",
            pinned=True,
        ),
        "Score": st.column_config.ProgressColumn(
            "Score",
            help="Combined turnaround opportunity score.",
            min_value=0,
            max_value=100,
            format="%.1f",
            width="medium",
        ),
        "Status": st.column_config.TextColumn(
            "Status",
            width="large",
        ),
        "Price": st.column_config.NumberColumn(
            "Price",
            format="$%.2f",
        ),
        "52W High": st.column_config.NumberColumn(
            "52W High",
            format="$%.2f",
        ),
        "Below High": st.column_config.NumberColumn(
            "Below High",
            format="%.2f%%",
        ),
        "Recovery Needed": st.column_config.NumberColumn(
            "Recovery Needed",
            help="Gain required to return to the 52-week high.",
            format="%.2f%%",
        ),
        "1M Return": st.column_config.NumberColumn(
            "1M Return",
            format="%.2f%%",
        ),
        "3M Return": st.column_config.NumberColumn(
            "3M Return",
            format="%.2f%%",
        ),
        "RSI": st.column_config.NumberColumn(
            "RSI",
            format="%.1f",
        ),
        "vs 20D MA": st.column_config.NumberColumn(
            "vs 20D MA",
            format="%.2f%%",
        ),
        "vs 50D MA": st.column_config.NumberColumn(
            "vs 50D MA",
            format="%.2f%%",
        ),
        "vs 200D MA": st.column_config.NumberColumn(
            "vs 200D MA",
            format="%.2f%%",
        ),
        "As Of": st.column_config.TextColumn(
            "As Of",
            width="small",
        ),
    },
)


# ---------------------------------------------------------------------------
# TOP OPPORTUNITY DETAILS
# ---------------------------------------------------------------------------

st.subheader("Top Opportunity Detail")

ticker_options = filtered_results["ticker"].tolist()

selected_ticker = st.selectbox(
    "Select an ETF",
    options=ticker_options,
    index=0,
)

selected_row = filtered_results.loc[
    filtered_results["ticker"] == selected_ticker
].iloc[0]

detail_1, detail_2, detail_3, detail_4 = st.columns(4)

detail_1.metric(
    "Opportunity Score",
    f"{selected_row['opportunity_score']:.1f}",
)

detail_2.metric(
    "Below 52W High",
    f"{selected_row['drawdown_pct']:.2f}%",
)

detail_3.metric(
    "Recovery Needed",
    f"{selected_row['recovery_required_pct']:.2f}%",
)

detail_4.metric(
    "RSI",
    f"{selected_row['rsi14']:.1f}",
)

trend_1, trend_2, trend_3 = st.columns(3)

trend_1.metric(
    "Distance from 20D MA",
    f"{selected_row['distance_from_ma20_pct']:.2f}%",
)

trend_2.metric(
    "Distance from 50D MA",
    f"{selected_row['distance_from_ma50_pct']:.2f}%",
)

trend_3.metric(
    "Distance from 200D MA",
    f"{selected_row['distance_from_ma200_pct']:.2f}%",
)

st.write(
    f"**Current classification:** "
    f"{selected_row['turnaround_status']}"
)

if selected_row["turnaround_status"] == "Confirmed Turnaround":
    st.success(
        "This ETF has the strongest combination of drawdown and "
        "trend confirmation in the current model."
    )
elif selected_row["turnaround_status"] in [
    "Improving",
    "Early Turnaround",
]:
    st.info(
        "This ETF is showing improving momentum, but the reversal is "
        "not yet fully confirmed."
    )
elif selected_row["turnaround_status"] == "Still Falling":
    st.error(
        "This ETF remains technically weak. The deep drawdown alone "
        "should not be treated as a buy signal."
    )
else:
    st.warning(
        "This ETF is deeply discounted, but the model has not found "
        "enough trend confirmation for a turnaround classification."
    )


# ---------------------------------------------------------------------------
# DOWNLOAD
# ---------------------------------------------------------------------------

st.subheader("Export Results")

csv_data = filtered_results.to_csv(index=False).encode("utf-8")

st.download_button(
    label="Download Filtered Results as CSV",
    data=csv_data,
    file_name="etf_turnaround_opportunities.csv",
    mime="text/csv",
)

st.markdown(
    """
    <div class="disclaimer">
        This dashboard is intended for research and screening only. A large
        drawdown can reflect temporary weakness or a lasting deterioration in
        the underlying market, sector, or strategy.
    </div>
    """,
    unsafe_allow_html=True,
)