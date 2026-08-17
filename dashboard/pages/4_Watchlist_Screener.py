"""Full watchlist ranked by proprietary score, filterable by sector."""

import streamlit as st

from dashboard.components.charts import score_status_color
from dashboard.components.db_queries import get_latest_scores

st.set_page_config(page_title="Watchlist Screener", page_icon="📋", layout="wide")
st.title("📋 Watchlist Screener")

scores = get_latest_scores()

if scores.empty:
    st.warning("No scores yet. Run the ingestion, LLM analysis, and scoring scripts first — see Home.")
    st.stop()

sectors = sorted(scores["sector"].dropna().unique().tolist())
selected_sectors = st.multiselect("Filter by sector", options=sectors, default=sectors)
filtered = scores[scores["sector"].isin(selected_sectors)].sort_values("final_score", ascending=False)

st.caption(f"{len(filtered)} of {len(scores)} companies shown")

for _, row in filtered.iterrows():
    with st.container(border=True):
        cols = st.columns([2, 3, 2, 2, 2, 1])
        cols[0].markdown(f"**{row['ticker']}**")
        cols[1].write(row["name"])
        cols[2].write(row["sector"])
        color = score_status_color(row["final_score"])
        cols[3].markdown(
            f"<span style='color:{color}; font-weight:600; font-size:1.1em'>{row['final_score']:.1f}</span>",
            unsafe_allow_html=True,
        )
        risk_flag = "🚩" * min(int(row["risk_flag_count"] or 0), 3)
        cols[4].write(risk_flag or "—")
        if cols[5].button("View", key=f"view_{row['ticker']}"):
            st.session_state["selected_ticker"] = row["ticker"]
            st.switch_page("pages/1_Company_Overview.py")
