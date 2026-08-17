"""Verifies the shared upsert helper is truly idempotent: re-running ingestion
must refresh existing rows in place, never duplicate them."""

import sqlite3
from pathlib import Path

import pytest

from ingestion.upsert_utils import get_or_create_company, insert_or_ignore, upsert

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    yield connection
    connection.close()


def test_upsert_refreshes_instead_of_duplicating(conn):
    company_id = get_or_create_company(conn, "TEST", sector="Technology")

    upsert(
        conn,
        "market_data",
        ["company_id", "date"],
        {"company_id": company_id, "date": "2026-01-02", "close": 100.0, "volume": 1000},
    )
    upsert(
        conn,
        "market_data",
        ["company_id", "date"],
        {"company_id": company_id, "date": "2026-01-02", "close": 105.0, "volume": 2000},
    )

    rows = conn.execute(
        "SELECT * FROM market_data WHERE company_id = ? AND date = ?", (company_id, "2026-01-02")
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["close"] == 105.0
    assert rows[0]["volume"] == 2000


def test_get_or_create_company_is_idempotent(conn):
    id_first = get_or_create_company(conn, "TEST", sector="Technology")
    id_second = get_or_create_company(conn, "TEST", sector="Technology")
    assert id_first == id_second

    count = conn.execute("SELECT COUNT(*) AS c FROM companies WHERE ticker = 'TEST'").fetchone()
    assert count["c"] == 1


def test_insert_or_ignore_skips_duplicates(conn):
    company_id = get_or_create_company(conn, "TEST")
    article = {
        "company_id": company_id,
        "article_hash": "abc123",
        "title": "Some headline",
        "publisher": "Reuters",
        "url": "https://example.com/a",
        "published_at": "2026-01-01T00:00:00Z",
        "summary_snippet": "snippet",
        "raw_json": "{}",
    }
    insert_or_ignore(conn, "news_articles", article)
    insert_or_ignore(conn, "news_articles", article)

    count = conn.execute(
        "SELECT COUNT(*) AS c FROM news_articles WHERE article_hash = 'abc123'"
    ).fetchone()
    assert count["c"] == 1
