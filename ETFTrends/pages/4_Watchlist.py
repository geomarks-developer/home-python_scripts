"""
ETFTrends - 200-Day MA Watchlist

Provides a visual monitor showing:
- Current price
- 50-day moving average
- 200-day moving average
- Distance above/below the 200-day MA
- 5-day movement toward/away from the 200-day MA
- 20-day movement toward/away from the 200-day MA
- Interactive historical chart
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

from core.database import (
    add_to_watchlist,
    get_watchlist,
    is_in_watchlist,
    remove_from_watchlist,
)


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="Watchlist | ETFTrends",
    page_icon="👀",
    layout="wide",
)


# ============================================================
# CONSTANTS
# ============================================================

NEAR_MA_THRESHOLD = 1.0

COLOR_STRONG = "#16a34a"
COLOR_APPROACHING = "#eab308"
COLOR_TESTING = "#f97316"
COLOR_WEAK = "#dc2626"
COLOR_NEUTRAL = "#64748b"


# ============================================================
# STYLING
# ============================================================

st.markdown(
    """
    <style>

    .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
    }

    .watch-card {
        border-radius: 14px;
        padding: 18px;
        margin-bottom: 12px;
        border: 1px solid rgba(128, 128, 128, 0.20);
    }

    .watch-symbol {
        font-size: 1.35rem;
        font-weight: 700;
        margin-bottom: 6px;
    }

    .watch-distance {
        font-size: 1.85rem;
        font-weight: 800;
        line-height: 1.1;
    }

    .watch-label {
        font-size: 0.85rem;
        opacity: 0.75;
        margin-top: 3px;
    }

    .watch-movement {
        margin-top: 12px;
        line-height: 1.55;
    }

    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# DATA FUNCTIONS
# ============================================================

@st.cache_data(ttl=900, show_spinner=False)
def load_etf_history(symbol: str) -> pd.DataFrame:
    """
    Download enough market history to calculate the 50 and 200
    trading-day moving averages.
    """

    symbol = symbol.strip().upper()

    history = yf.download(
        symbol,
        period="2y",
        auto_adjust=True,
        progress=False,
        threads=False,
    )

    if history is None or history.empty:
        return pd.DataFrame()

    # yfinance can return MultiIndex columns.
    if isinstance(history.columns, pd.MultiIndex):
        history.columns = history.columns.get_level_values(0)

    if "Close" not in history.columns:
        return pd.DataFrame()

    df = history[["Close"]].copy()

    df["MA50"] = df["Close"].rolling(50).mean()
    df["MA200"] = df["Close"].rolling(200).mean()

    # Percentage distance between price and 200-day MA.
    df["Pct_vs_MA200"] = (
        (df["Close"] / df["MA200"]) - 1
    ) * 100

    df.dropna(subset=["MA200", "Pct_vs_MA200"], inplace=True)

    return df


def get_distance_at_offset(
    df: pd.DataFrame,
    offset: int,
) -> float | None:
    """
    Get % distance from the 200-day MA a given number
    of trading rows ago.
    """

    if df.empty or len(df) <= offset:
        return None

    value = df["Pct_vs_MA200"].iloc[-1 - offset]

    if pd.isna(value):
        return None

    return float(value)


# ============================================================
# MOVEMENT LOGIC
# ============================================================

def movement_toward_or_away(
    current: float,
    previous: float | None,
) -> tuple[str, str]:
    """
    Determine whether price is moving toward or away from
    the 200-day moving average.

    Comparing absolute distance handles both sides of the MA:

        +8 -> +5 = toward
        +5 -> +8 = away

        -8 -> -5 = toward
        -5 -> -8 = away
    """

    if previous is None:
        return "—", "Not enough data"

    current_distance = abs(current)
    previous_distance = abs(previous)

    tolerance = 0.10

    if abs(current_distance - previous_distance) < tolerance:
        return "→", "Holding"

    if current_distance < previous_distance:
        return "→", "Toward MA"

    return "←", "Away from MA"


# ============================================================
# STATUS LOGIC
# ============================================================

def get_status(
    current: float,
    previous_5: float | None,
) -> tuple[str, str, str]:
    """
    Return:
        status label
        status color
        icon
    """

    if abs(current) <= NEAR_MA_THRESHOLD:
        return (
            "Testing 200 MA",
            COLOR_TESTING,
            "🟠",
        )

    if previous_5 is None:
        if current > 0:
            return (
                "Above 200 MA",
                COLOR_STRONG,
                "🟢",
            )

        return (
            "Below 200 MA",
            COLOR_WEAK,
            "🔴",
        )

    moving_toward = abs(current) < abs(previous_5)

    if current > 0:

        if moving_toward:
            return (
                "Above • Moving Toward",
                COLOR_APPROACHING,
                "🟡",
            )

        return (
            "Above • Strengthening",
            COLOR_STRONG,
            "🟢",
        )

    if moving_toward:
        return (
            "Below • Moving Toward",
            COLOR_APPROACHING,
            "🟡",
        )

    return (
        "Below • Weakening",
        COLOR_WEAK,
        "🔴",
    )


# ============================================================
# ETF SNAPSHOT
# ============================================================

def build_snapshot(symbol: str) -> dict | None:

    df = load_etf_history(symbol)

    if df.empty:
        return None

    latest = df.iloc[-1]

    current_distance = float(latest["Pct_vs_MA200"])

    distance_5 = get_distance_at_offset(df, 5)
    distance_20 = get_distance_at_offset(df, 20)

    arrow_5, movement_5 = movement_toward_or_away(
        current_distance,
        distance_5,
    )

    arrow_20, movement_20 = movement_toward_or_away(
        current_distance,
        distance_20,
    )

    status, color, icon = get_status(
        current_distance,
        distance_5,
    )

    return {
        "symbol": symbol,
        "price": float(latest["Close"]),
        "ma50": float(latest["MA50"])
        if not pd.isna(latest["MA50"])
        else None,
        "ma200": float(latest["MA200"]),
        "distance": current_distance,
        "distance_5": distance_5,
        "distance_20": distance_20,
        "movement_5": movement_5,
        "movement_20": movement_20,
        "arrow_5": arrow_5,
        "arrow_20": arrow_20,
        "status": status,
        "color": color,
        "icon": icon,
        "history": df,
    }


# ============================================================
# CARD
# ============================================================

def render_watch_card(snapshot: dict):
    symbol = snapshot["symbol"]
    distance = snapshot["distance"]

    distance_5 = snapshot["distance_5"]
    distance_20 = snapshot["distance_20"]

    d5_text = (
        f"{distance_5:+.1f}%"
        if distance_5 is not None
        else "—"
    )

    d20_text = (
        f"{distance_20:+.1f}%"
        if distance_20 is not None
        else "—"
    )

    current_text = f"{distance:+.1f}%"

    html = f"""
<div class="watch-card" style="border-left: 7px solid {snapshot['color']};">
<div class="watch-symbol">{snapshot['icon']} {symbol}</div>
<div class="watch-distance" style="color:{snapshot['color']};">{current_text}</div>
<div class="watch-label">vs 200-Day MA</div>
<div style="font-weight:700; color:{snapshot['color']}; margin-top:8px;">
{snapshot['status']}
</div>
<div class="watch-movement">
<b>5D:</b> {snapshot['arrow_5']} {snapshot['movement_5']}
<span style="opacity:.65;">({d5_text} → {current_text})</span>
<br>
<b>20D:</b> {snapshot['arrow_20']} {snapshot['movement_20']}
<span style="opacity:.65;">({d20_text} → {current_text})</span>
</div>
</div>
"""

    st.markdown(
        html,
        unsafe_allow_html=True,
    )

# ============================================================
# CHART
# ============================================================

def render_chart(snapshot: dict):

    df = snapshot["history"].copy()

    # Last year is enough for the displayed chart.
    chart_df = df.tail(252)

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=chart_df.index,
            y=chart_df["Close"],
            name="Price",
            line=dict(
                color="#2563eb",
                width=2.5,
            ),
        )
    )

    fig.add_trace(
        go.Scatter(
            x=chart_df.index,
            y=chart_df["MA50"],
            name="50-Day MA",
            line=dict(
                color="#f59e0b",
                width=1.8,
            ),
        )
    )

    fig.add_trace(
        go.Scatter(
            x=chart_df.index,
            y=chart_df["MA200"],
            name="200-Day MA",
            line=dict(
                color="#dc2626",
                width=2.2,
            ),
        )
    )

    fig.update_layout(
        title=f"{snapshot['symbol']} Price vs Moving Averages",
        height=520,
        margin=dict(
            l=20,
            r=20,
            t=60,
            b=20,
        ),
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
        ),
    )

    fig.update_xaxes(
        title=None,
        rangeslider_visible=False,
    )

    fig.update_yaxes(
        title="Price",
        tickprefix="$",
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
    )


# ============================================================
# HEADER
# ============================================================

st.title("👀 200-Day MA Watchlist")

st.caption(
    "Monitor ETF position relative to the 200-day moving average "
    "and see whether each ETF is moving toward or away from it."
)


# ============================================================
# WATCHLIST CONTROLS
# ============================================================

st.subheader("Watchlist")

control_col1, control_col2 = st.columns(
    [4, 1]
)

with control_col1:

    new_symbol = st.text_input(
        "Add ETF",
        placeholder="Enter ticker, for example VOO",
        label_visibility="collapsed",
    ).strip().upper()


with control_col2:

    add_clicked = st.button(
        "➕ Add",
        use_container_width=True,
        type="primary",
    )


if add_clicked:

    if not new_symbol:

        st.warning("Enter an ETF ticker first.")

    elif is_in_watchlist(new_symbol):

        st.info(
            f"{new_symbol} is already in the watchlist."
        )

    else:

        # Validate market data before saving.
        with st.spinner(f"Checking {new_symbol}..."):

            validation = load_etf_history(new_symbol)

        if validation.empty:

            st.error(
                f"No usable market data was found for {new_symbol}."
            )

        else:

            added = add_to_watchlist(new_symbol)

            if added:
                load_etf_history.clear()

                st.success(
                    f"{new_symbol} added to the watchlist."
                )

                st.rerun()


# ============================================================
# LOAD WATCHLIST
# ============================================================

symbols = get_watchlist()


if not symbols:

    st.info(
        "Your 200-day MA watchlist is empty. "
        "Add an ETF above to get started."
    )

    st.stop()


# ============================================================
# REFRESH / REMOVE
# ============================================================

left, right = st.columns([3, 1])

with left:

    st.caption(
        f"{len(symbols)} ETF"
        f"{'s' if len(symbols) != 1 else ''} being monitored"
    )


with right:

    if st.button(
        "🔄 Refresh Data",
        use_container_width=True,
    ):
        load_etf_history.clear()
        st.rerun()


# ============================================================
# BUILD SNAPSHOTS
# ============================================================

snapshots = []

with st.spinner("Updating watchlist..."):

    for symbol in symbols:

        snapshot = build_snapshot(symbol)

        if snapshot is not None:
            snapshots.append(snapshot)


if not snapshots:

    st.error(
        "Market data could not be loaded for the watchlist."
    )

    st.stop()


# ============================================================
# MA MONITOR
# ============================================================

st.divider()

st.subheader("200-Day MA Monitor")

st.caption(
    "Color shows current technical position. "
    "Movement shows whether the ETF is approaching or "
    "moving away from its 200-day MA."
)


# Put ETFs closest to the MA first.
snapshots.sort(
    key=lambda item: abs(item["distance"])
)


# ============================================================
# SUMMARY COUNTS
# ============================================================

above_count = sum(
    1 for item in snapshots
    if item["distance"] > NEAR_MA_THRESHOLD
)

testing_count = sum(
    1 for item in snapshots
    if abs(item["distance"]) <= NEAR_MA_THRESHOLD
)

below_count = sum(
    1 for item in snapshots
    if item["distance"] < -NEAR_MA_THRESHOLD
)


metric1, metric2, metric3 = st.columns(3)

metric1.metric(
    "Above 200 MA",
    above_count,
)

metric2.metric(
    "Testing MA",
    testing_count,
)

metric3.metric(
    "Below 200 MA",
    below_count,
)


# ============================================================
# WATCHLIST CARDS
# ============================================================

st.markdown("### Distance & Movement")

for snapshot in snapshots:

    col_card, col_remove = st.columns(
        [12, 1],
        vertical_alignment="center",
    )

    with col_card:
        render_watch_card(snapshot)

    with col_remove:

        if st.button(
            "✕",
            key=f"remove_{snapshot['symbol']}",
            help=f"Remove {snapshot['symbol']}",
            use_container_width=True,
        ):

            remove_from_watchlist(
                snapshot["symbol"]
            )

            st.rerun()


# ============================================================
# DETAILED TABLE
# ============================================================

st.divider()

st.subheader("Technical Snapshot")

table_rows = []

for snapshot in snapshots:

    table_rows.append(
        {
            "ETF": snapshot["symbol"],
            "Price": snapshot["price"],
            "200 MA": snapshot["ma200"],
            "vs 200 MA": snapshot["distance"],
            "5D": snapshot["movement_5"],
            "20D": snapshot["movement_20"],
            "Status": snapshot["status"],
        }
    )


table_df = pd.DataFrame(table_rows)


def color_ma_distance(value):
    """
    Color the vs 200 MA cell without requiring matplotlib.
    """

    if pd.isna(value):
        return ""

    value = float(value)

    if value >= 10:
        return "background-color: #166534; color: white; font-weight: 700;"

    if value >= 5:
        return "background-color: #16a34a; color: white; font-weight: 700;"

    if value > 1:
        return "background-color: #86efac; color: #052e16; font-weight: 700;"

    if value >= -1:
        return "background-color: #f97316; color: white; font-weight: 700;"

    if value > -5:
        return "background-color: #fca5a5; color: #450a0a; font-weight: 700;"

    if value > -10:
        return "background-color: #dc2626; color: white; font-weight: 700;"

    return "background-color: #7f1d1d; color: white; font-weight: 700;"


styled_table = (
    table_df.style
    .format(
        {
            "Price": "${:,.2f}",
            "200 MA": "${:,.2f}",
            "vs 200 MA": "{:+.2f}%",
        }
    )
    .map(
        color_ma_distance,
        subset=["vs 200 MA"],
    )
)


st.dataframe(
    styled_table,
    use_container_width=True,
    hide_index=True,
)


# ============================================================
# DETAIL CHART
# ============================================================

st.divider()

st.subheader("ETF Trend")

chart_symbols = [
    snapshot["symbol"]
    for snapshot in snapshots
]


selected_symbol = st.selectbox(
    "Select ETF",
    chart_symbols,
)


selected_snapshot = next(
    item
    for item in snapshots
    if item["symbol"] == selected_symbol
)


# ============================================================
# SELECTED ETF SUMMARY
# ============================================================

m1, m2, m3, m4 = st.columns(4)

m1.metric(
    "Price",
    f"${selected_snapshot['price']:,.2f}",
)

m2.metric(
    "200-Day MA",
    f"${selected_snapshot['ma200']:,.2f}",
)

m3.metric(
    "vs 200 MA",
    f"{selected_snapshot['distance']:+.2f}%",
)

m4.metric(
    "Status",
    selected_snapshot["status"],
)


render_chart(selected_snapshot)


# ============================================================
# LEGEND
# ============================================================

st.divider()

with st.expander("How to read the MA Monitor"):

    st.markdown(
        """
        **🟢 Above + Strengthening**

        The ETF is above its 200-day moving average and its
        distance from the MA is increasing.

        **🟡 Above + Moving Toward**

        The ETF remains above the 200-day MA but is moving
        closer to it.

        **🟠 Testing 200 MA**

        The ETF is within approximately 1% of the 200-day MA.

        **🟡 Below + Moving Toward**

        The ETF is below the 200-day MA but is moving closer
        to reclaiming it.

        **🔴 Below + Weakening**

        The ETF is below the 200-day MA and moving farther
        away from it.

        **5D / 20D**

        These compare today's percentage distance from the
        200-day MA with the distance 5 and 20 trading sessions
        ago.
        """
    )