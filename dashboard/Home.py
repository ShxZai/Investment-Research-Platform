"""Streamlit multipage entrypoint. Run with: streamlit run dashboard/Home.py"""

import streamlit as st

from analysis.llm_client import api_key_configured
from dashboard.components.db_queries import clear_all_caches, get_latest_scores, get_watchlist_companies

st.set_page_config(page_title="Investment Research Platform", page_icon="📊", layout="wide")

st.title("📊 Investment Research Platform")
st.caption(
    "Quantitative fundamentals + AI-analyzed news sentiment, blended into one "
    "proprietary score per company. Use the sidebar to navigate."
)

if st.sidebar.button("🔄 Refresh data", help="Clear cached reads and pull the latest from the database"):
    clear_all_caches()
    st.rerun()

if not api_key_configured():
    st.info(
        "ANTHROPIC_API_KEY is not set — the AI Research Assistant page and new LLM analysis runs "
        "won't work until it's configured in .env. Everything else (fundamentals, market data, "
        "scoring, screener) works without it.",
        icon="🔑",
    )

companies = get_watchlist_companies()
scores = get_latest_scores()

col1, col2, col3 = st.columns(3)
col1.metric("Companies tracked", len(companies))
col2.metric("Companies scored", len(scores))
if not scores.empty:
    col3.metric("Average score", f"{scores['final_score'].mean():.1f}")
else:
    col3.metric("Average score", "—")

st.subheader("Top-ranked companies")
if scores.empty:
    st.warning(
        "No scores yet. Run `python scripts/run_ingestion.py`, then `python scripts/run_llm_analysis.py` "
        "(optional but recommended), then `python scripts/run_scoring.py`."
    )
else:
    top5 = scores.head(5)[["ticker", "name", "sector", "final_score", "quant_score", "sentiment_score"]]
    st.dataframe(top5, hide_index=True, use_container_width=True)

st.page_link("pages/4_Watchlist_Screener.py", label="Open the full Watchlist Screener →")
