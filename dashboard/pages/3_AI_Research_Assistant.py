"""Live chat, backed by Claude Sonnet, grounded in the selected company's data.
The only dashboard page that makes on-demand LLM calls — never cached."""

import streamlit as st

from analysis.llm_client import api_key_configured, chat
from dashboard.components.db_queries import (
    get_latest_key_stats,
    get_latest_llm_analysis,
    get_latest_score_breakdown,
    get_watchlist_companies,
)

st.set_page_config(page_title="AI Research Assistant", page_icon="🤖", layout="wide")
st.title("🤖 AI Research Assistant")

if not api_key_configured():
    st.warning(
        "ANTHROPIC_API_KEY is not set. Copy `.env.example` to `.env`, add your key from "
        "https://console.anthropic.com, and restart the app to use this page.",
        icon="🔑",
    )
    st.stop()

companies = get_watchlist_companies()
if companies.empty:
    st.warning("No companies ingested yet. Run `python scripts/run_ingestion.py` first.")
    st.stop()

ticker = st.selectbox("Ask about", options=companies["ticker"].tolist())
company_row = companies[companies["ticker"] == ticker].iloc[0]


def build_context_block(ticker: str) -> str:
    key_stats = get_latest_key_stats(ticker) or {}
    score = get_latest_score_breakdown(ticker) or {}
    analysis = get_latest_llm_analysis(ticker) or {}

    lines = [f"Company: {company_row['name']} ({ticker}), sector: {company_row['sector']}"]
    if key_stats:
        lines.append(
            f"Key stats: market_cap={key_stats.get('market_cap')}, pe_ratio={key_stats.get('pe_ratio')}, "
            f"pb_ratio={key_stats.get('pb_ratio')}, ev_ebitda={key_stats.get('ev_ebitda')}"
        )
    if score:
        lines.append(
            f"Proprietary score: final={score.get('final_score')}, quant={score.get('quant_score')}, "
            f"sentiment={score.get('sentiment_score')}, risks_flagged={score.get('risk_flag_count')}"
        )
    if analysis:
        lines.append(f"Latest news summary: {analysis.get('summary')}")
        if analysis.get("risks"):
            lines.append("Risks: " + "; ".join(r["description"] for r in analysis["risks"]))
        if analysis.get("opportunities"):
            lines.append("Opportunities: " + "; ".join(o["description"] for o in analysis["opportunities"]))
    return "\n".join(lines)


if "chat_messages" not in st.session_state or st.session_state.get("chat_ticker") != ticker:
    st.session_state["chat_messages"] = []
    st.session_state["chat_ticker"] = ticker

for msg in st.session_state["chat_messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if question := st.chat_input(f"Ask a question about {ticker}..."):
    st.session_state["chat_messages"].append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    context_block = build_context_block(ticker)
    system_turn = (
        "You are an investment research assistant. Answer questions about the company below "
        "using only the provided data. If the data doesn't cover the question, say so rather "
        "than guessing.\n\n" + context_block
    )
    api_messages = [{"role": "user", "content": system_turn}] + [
        {"role": m["role"], "content": m["content"]} for m in st.session_state["chat_messages"]
    ]

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                answer = chat(api_messages)
            except Exception as exc:  # noqa: BLE001 — surface API errors inline, not a stack trace
                answer = f"Sorry, the request failed: {exc}"
        st.markdown(answer)
    st.session_state["chat_messages"].append({"role": "assistant", "content": answer})
