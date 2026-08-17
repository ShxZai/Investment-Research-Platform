"""Single-company deep dive: price, fundamentals, score breakdown, AI news analysis."""

import streamlit as st

from dashboard.components.charts import price_history_chart, score_breakdown_chart, score_gauge
from dashboard.components.db_queries import (
    get_articles_by_ids,
    get_fundamentals_history,
    get_latest_key_stats,
    get_latest_llm_analysis,
    get_latest_score_breakdown,
    get_price_history,
    get_watchlist_companies,
)

st.set_page_config(page_title="Company Overview", page_icon="🔎", layout="wide")
st.title("🔎 Company Overview")

companies = get_watchlist_companies()
if companies.empty:
    st.warning("No companies ingested yet. Run `python scripts/run_ingestion.py` first.")
    st.stop()

tickers = companies["ticker"].tolist()
default_index = tickers.index(st.session_state["selected_ticker"]) if "selected_ticker" in st.session_state and st.session_state["selected_ticker"] in tickers else 0
ticker = st.selectbox("Company", options=tickers, index=default_index)
st.session_state["selected_ticker"] = ticker

company_row = companies[companies["ticker"] == ticker].iloc[0]
st.subheader(f"{company_row['name']} ({ticker}) — {company_row['sector'] or 'Sector unknown'}")

price_df = get_price_history(ticker)
key_stats = get_latest_key_stats(ticker)
score = get_latest_score_breakdown(ticker)

left, right = st.columns([2, 1])

with left:
    if price_df.empty:
        st.info("No price history yet.")
    else:
        st.plotly_chart(price_history_chart(price_df, ticker), use_container_width=True)

    st.markdown("#### Fundamentals (annual)")
    fundamentals = get_fundamentals_history(ticker)
    if fundamentals.empty:
        st.info("No fundamentals data yet.")
    else:
        display_cols = [
            "period_end_date", "revenue", "net_income", "gross_profit",
            "operating_income", "total_assets", "total_equity", "free_cash_flow", "source",
        ]
        st.dataframe(
            fundamentals[display_cols].set_index("period_end_date"),
            use_container_width=True,
        )

with right:
    st.markdown("#### Key stats")
    if key_stats:
        st.metric("Market cap", f"${key_stats['market_cap']:,.0f}" if key_stats["market_cap"] else "—")
        st.metric("P/E ratio", f"{key_stats['pe_ratio']:.1f}" if key_stats["pe_ratio"] else "—")
        st.metric("P/B ratio", f"{key_stats['pb_ratio']:.1f}" if key_stats["pb_ratio"] else "—")
        st.metric("52wk range", (
            f"${key_stats['fifty_two_week_low']:.0f} - ${key_stats['fifty_two_week_high']:.0f}"
            if key_stats["fifty_two_week_low"] else "—"
        ))
    else:
        st.info("No key stats yet.")

st.divider()
st.markdown("### Proprietary Score")
if score is None:
    st.warning("No score yet. Run `python scripts/run_scoring.py --ticker " + ticker + "`.")
else:
    score_col1, score_col2 = st.columns([1, 2])
    with score_col1:
        st.plotly_chart(score_gauge(score["final_score"]), use_container_width=True)
        st.caption(f"Computed {score['computed_at']}")
    with score_col2:
        categories = {
            k: v for k, v in score["component_breakdown"].get("quant_categories", {}).items()
            if isinstance(v, (int, float))
        }
        if categories:
            st.plotly_chart(score_breakdown_chart(categories), use_container_width=True)
        st.caption(
            f"Quant: {score['quant_score']:.1f} · "
            f"Sentiment: {score['sentiment_score']:.1f}" if score["sentiment_score"] is not None
            else f"Quant: {score['quant_score']:.1f} · Sentiment: n/a"
        )
        if score["risk_flag_count"]:
            st.caption(f"⚠️ {score['risk_flag_count']} risk(s) flagged, -{score['risk_penalty']:.0f} pts penalty")

st.divider()
st.markdown("### AI News Analysis")
analysis = get_latest_llm_analysis(ticker)
if analysis is None:
    st.info(
        "No AI analysis yet. Run `python scripts/run_llm_analysis.py` (requires ANTHROPIC_API_KEY)."
    )
else:
    st.markdown(f"**Sentiment: {analysis['sentiment_label']}** ({analysis['sentiment_score']:+.2f}, "
                f"confidence {analysis['confidence']:.0%})")
    st.write(analysis["summary"])

    if analysis["key_themes"]:
        st.markdown(" ".join(f"`{theme}`" for theme in analysis["key_themes"]))

    risk_col, opp_col = st.columns(2)
    with risk_col:
        st.markdown("**Risks**")
        if analysis["risks"]:
            for r in analysis["risks"]:
                st.markdown(f"- **[{r['severity']}]** {r['description']} _{r['category']}_")
        else:
            st.caption("None flagged.")
    with opp_col:
        st.markdown("**Opportunities**")
        if analysis["opportunities"]:
            for o in analysis["opportunities"]:
                st.markdown(f"- **[{o['potential_impact']}]** {o['description']} _{o['category']}_")
        else:
            st.caption("None flagged.")

    st.markdown("**Source articles**")
    articles = get_articles_by_ids(tuple(analysis["source_article_ids"]))
    for _, a in articles.iterrows():
        st.markdown(f"- [{a['title']}]({a['url']}) — {a['publisher']} ({a['published_at']})")
