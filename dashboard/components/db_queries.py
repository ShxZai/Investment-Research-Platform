"""Cached read layer every dashboard page goes through. Each function opens a
short-lived connection and returns plain data (DataFrames/dicts/lists), never a
live connection or cursor, so st.cache_data can serialize and reuse results."""

import json

import pandas as pd
import streamlit as st

from db.connection import get_connection

DEFAULT_TTL = 900  # 15 minutes


@st.cache_data(ttl=DEFAULT_TTL)
def get_watchlist_companies() -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT id, ticker, name, sector, industry FROM companies WHERE is_active = 1 ORDER BY ticker",
            conn,
        )


@st.cache_data(ttl=DEFAULT_TTL)
def get_latest_scores() -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT c.ticker, c.name, c.sector, cs.final_score, cs.quant_score,
                   cs.sentiment_score, cs.risk_flag_count, cs.risk_penalty, cs.computed_at
            FROM companies c
            JOIN company_scores cs ON cs.company_id = c.id
            JOIN (
                SELECT company_id, MAX(computed_at) AS latest
                FROM company_scores GROUP BY company_id
            ) l ON cs.company_id = l.company_id AND cs.computed_at = l.latest
            WHERE c.is_active = 1
            ORDER BY cs.final_score DESC
            """,
            conn,
        )


@st.cache_data(ttl=DEFAULT_TTL)
def get_latest_score_breakdown(ticker: str) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT cs.* FROM company_scores cs
            JOIN companies c ON c.id = cs.company_id
            WHERE c.ticker = ?
            ORDER BY cs.computed_at DESC LIMIT 1
            """,
            (ticker,),
        ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["component_breakdown"] = json.loads(result["component_breakdown"] or "{}")
    return result


@st.cache_data(ttl=3600)
def get_price_history(ticker: str, days: int = 365) -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT m.date, m.open, m.high, m.low, m.close, m.adj_close, m.volume
            FROM market_data m
            JOIN companies c ON c.id = m.company_id
            WHERE c.ticker = ? AND m.date >= date('now', ?)
            ORDER BY m.date
            """,
            conn,
            params=(ticker, f"-{days} days"),
        )


@st.cache_data(ttl=DEFAULT_TTL)
def get_fundamentals_history(ticker: str, limit: int = 8) -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT f.* FROM fundamentals f
            JOIN companies c ON c.id = f.company_id
            WHERE c.ticker = ? AND f.period_type = 'FY'
            ORDER BY f.period_end_date DESC LIMIT ?
            """,
            conn,
            params=(ticker, limit),
        )


@st.cache_data(ttl=DEFAULT_TTL)
def get_latest_key_stats(ticker: str) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT k.* FROM key_stats_snapshots k
            JOIN companies c ON c.id = k.company_id
            WHERE c.ticker = ? ORDER BY k.snapshot_date DESC LIMIT 1
            """,
            (ticker,),
        ).fetchone()
    return dict(row) if row else None


@st.cache_data(ttl=DEFAULT_TTL)
def get_latest_llm_analysis(ticker: str) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT l.* FROM llm_news_analysis l
            JOIN companies c ON c.id = l.company_id
            WHERE c.ticker = ? ORDER BY l.created_at DESC LIMIT 1
            """,
            (ticker,),
        ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["risks"] = json.loads(result["risks"] or "[]")
    result["opportunities"] = json.loads(result["opportunities"] or "[]")
    result["key_themes"] = json.loads(result["key_themes"] or "[]")
    result["source_article_ids"] = json.loads(result["source_article_ids"] or "[]")
    return result


@st.cache_data(ttl=DEFAULT_TTL)
def get_articles_by_ids(article_ids: tuple[int, ...]) -> pd.DataFrame:
    if not article_ids:
        return pd.DataFrame(columns=["title", "publisher", "url", "published_at"])
    placeholders = ", ".join("?" * len(article_ids))
    with get_connection() as conn:
        return pd.read_sql_query(
            f"SELECT title, publisher, url, published_at FROM news_articles "
            f"WHERE id IN ({placeholders}) ORDER BY published_at DESC",
            conn,
            params=article_ids,
        )


def clear_all_caches() -> None:
    st.cache_data.clear()
