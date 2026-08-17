"""Side-by-side comparison of 2-5 companies: ratios, score, price performance, sentiment."""

import pandas as pd
import streamlit as st

from dashboard.components.charts import comparison_price_chart
from dashboard.components.db_queries import (
    get_latest_key_stats,
    get_latest_llm_analysis,
    get_latest_score_breakdown,
    get_price_history,
    get_watchlist_companies,
)

st.set_page_config(page_title="Compare Companies", page_icon="⚖️", layout="wide")
st.title("⚖️ Compare Companies")

companies = get_watchlist_companies()
if companies.empty:
    st.warning("No companies ingested yet. Run `python scripts/run_ingestion.py` first.")
    st.stop()

tickers = companies["ticker"].tolist()
default_selection = tickers[: min(3, len(tickers))]
selected = st.multiselect("Companies to compare (2-5)", options=tickers, default=default_selection, max_selections=5)

if len(selected) < 2:
    st.info("Select at least 2 companies to compare.")
    st.stop()

st.markdown("### Price performance (normalized)")
price_by_ticker = {t: get_price_history(t) for t in selected}
st.plotly_chart(comparison_price_chart(price_by_ticker), use_container_width=True)

st.markdown("### Metrics & score")
rows = []
for t in selected:
    key_stats = get_latest_key_stats(t) or {}
    score = get_latest_score_breakdown(t) or {}
    analysis = get_latest_llm_analysis(t) or {}
    rows.append(
        {
            "Ticker": t,
            "P/E": key_stats.get("pe_ratio"),
            "P/B": key_stats.get("pb_ratio"),
            "EV/EBITDA": key_stats.get("ev_ebitda"),
            "Market cap": key_stats.get("market_cap"),
            "Final score": score.get("final_score"),
            "Quant score": score.get("quant_score"),
            "Sentiment score": score.get("sentiment_score"),
            "Risks flagged": score.get("risk_flag_count"),
            "News sentiment": analysis.get("sentiment_label"),
        }
    )

df = pd.DataFrame(rows).set_index("Ticker")
st.dataframe(df, use_container_width=True)
