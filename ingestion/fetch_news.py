"""Recent news headlines from yfinance .news -> news_articles.

yfinance's news payload shape has changed across versions (flat dict vs a nested
"content" dict) — normalize both so this keeps working regardless of which shape
the installed version returns. Articles are immutable once captured: dedup via
a content hash and INSERT OR IGNORE, never updated.
"""

import hashlib
import json
import sys
from datetime import datetime, timezone

import yfinance as yf

from db.connection import get_connection
from ingestion.upsert_utils import get_or_create_company, insert_or_ignore

MAX_ARTICLES_PER_FETCH = 20


def _normalize(item: dict) -> tuple[str | None, str | None, str | None, str | None, str | None]:
    content = item.get("content") if isinstance(item.get("content"), dict) else None
    if content:
        title = content.get("title")
        publisher = (content.get("provider") or {}).get("displayName")
        url = (content.get("canonicalUrl") or {}).get("url") or (
            content.get("clickThroughUrl") or {}
        ).get("url")
        published_at = content.get("pubDate")
        summary = content.get("summary") or content.get("description")
    else:
        title = item.get("title")
        publisher = item.get("publisher")
        url = item.get("link")
        ts = item.get("providerPublishTime")
        published_at = (
            datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts else None
        )
        summary = item.get("summary")
    return title, publisher, url, published_at, summary


def fetch_news_for_company(conn, ticker: str, company_id: int) -> int:
    items = yf.Ticker(ticker).news or []
    written = 0
    for item in items[:MAX_ARTICLES_PER_FETCH]:
        title, publisher, url, published_at, summary = _normalize(item)
        if not title:
            continue
        hash_source = url or f"{title}|{publisher}"
        article_hash = hashlib.sha256(hash_source.encode("utf-8")).hexdigest()

        insert_or_ignore(
            conn,
            "news_articles",
            {
                "company_id": company_id,
                "article_hash": article_hash,
                "title": title,
                "publisher": publisher,
                "url": url,
                "published_at": published_at,
                "summary_snippet": (summary[:1000] if summary else None),
                "raw_json": json.dumps(item, default=str),
            },
        )
        written += 1
    return written


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    with get_connection() as conn:
        company_id = get_or_create_company(conn, ticker)
        n = fetch_news_for_company(conn, ticker, company_id)
        print(f"{ticker}: processed {n} news items (duplicates skipped automatically)")
