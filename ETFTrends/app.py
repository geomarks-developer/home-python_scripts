"""
ETFTrends
=========

Application navigation.
"""

import streamlit as st


# ============================================================
# NAVIGATION
# ============================================================

pages = [
    st.Page(
        "pages/0_Summary.py",
        title="Summary",
        icon="📈",
        default=True,
    ),

    st.Page(
        "pages/1_Screener.py",
        title="Screener",
        icon="🔎",
    ),

    st.Page(
        "pages/2_Markets.py",
        title="Markets",
        icon="🌎",
    ),

    st.Page(
        "pages/3_Portfolio.py",
        title="Portfolio",
        icon="💼",
    ),

    st.Page(
        "pages/4_Watchlist.py",
        title="Watchlist",
        icon="👀",
    ),
    st.Page(
        "pages/5_Turnaround_Opportunities.py",
        title="Turnaround Opportunities",
        icon="🔄",
    ),
    st.Page(
        "pages/4_Compare.py",
        title="Compare",
        icon="⚖️",
    ),
    
    st.Page(
        "pages/5_Details.py",
        title="Details",
        icon="📊",
    ),

    st.Page(
        "pages/6_Score_Guide.py",
        title="Score Guide",
        icon="📖",
    ),
]


navigation = st.navigation(
    pages,
    position="sidebar",
)

navigation.run()