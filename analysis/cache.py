"""Idempotency check — the primary LLM cost control. Before ever calling the API,
compute a content hash of the article batch and check whether a fresh analysis
already exists for it. Prompt caching (in llm_client.py) only avoids re-paying for
the shared system prompt; this is what avoids re-paying for the same articles."""

import hashlib
from datetime import datetime, timezone


def compute_article_batch_hash(article_ids: list[int]) -> str:
    joined = ",".join(str(i) for i in sorted(article_ids))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def is_analysis_needed(conn, company_id: int, article_batch_hash: str, staleness_days: int) -> bool:
    row = conn.execute(
        """SELECT created_at FROM llm_news_analysis
           WHERE company_id = ? AND article_batch_hash = ?
           ORDER BY created_at DESC LIMIT 1""",
        (company_id, article_batch_hash),
    ).fetchone()
    if row is None:
        return True  # never analyzed this exact set of articles

    created_at = datetime.fromisoformat(row["created_at"]).replace(tzinfo=timezone.utc)
    age_days = (datetime.now(timezone.utc) - created_at).days
    return age_days >= staleness_days  # same articles, but stale enough to re-check sentiment
