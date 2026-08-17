"""Orchestrates the combined news-analysis call for one company: pull recent
articles -> idempotency check -> build prompt -> call Claude -> persist result."""

import json
from datetime import datetime, timezone

from analysis.cache import compute_article_batch_hash, is_analysis_needed
from analysis.llm_client import analyze_news
from analysis.prompts import build_user_prompt
from analysis.schemas import NewsAnalysisResult
from config.loader import load_llm_settings
from ingestion.upsert_utils import upsert

# Approximate, base-rate-only pricing for cost logging (ignores cache/batch
# discounts) — for visibility, not billing accuracy. See PLAN.md for current rates.
PRICING_PER_MTOK = {
    "claude-haiku-4-5-20251001": {"input": 1.0, "output": 5.0},
    "claude-sonnet-5": {"input": 2.0, "output": 10.0},
}


def estimate_cost_usd(usage: dict, model: str) -> float:
    rates = PRICING_PER_MTOK.get(model)
    if not rates:
        return 0.0
    return (
        usage["input_tokens"] * rates["input"] + usage["output_tokens"] * rates["output"]
    ) / 1_000_000


def get_recent_articles(conn, company_id: int, limit: int) -> list[dict]:
    rows = conn.execute(
        """SELECT id, title, published_at, summary_snippet FROM news_articles
           WHERE company_id = ? ORDER BY published_at DESC LIMIT ?""",
        (company_id, limit),
    ).fetchall()
    return [dict(row) for row in rows]


def persist_analysis(
    conn,
    company_id: int,
    article_batch_hash: str,
    article_ids: list[int],
    result: NewsAnalysisResult,
    usage: dict,
    model: str,
    cost_usd: float,
) -> None:
    upsert(
        conn,
        "llm_news_analysis",
        ["company_id", "article_batch_hash"],
        {
            "company_id": company_id,
            "article_batch_hash": article_batch_hash,
            "source_article_ids": json.dumps(article_ids),
            "summary": result.summary,
            "risks": json.dumps([r.model_dump() for r in result.risks]),
            "opportunities": json.dumps([o.model_dump() for o in result.opportunities]),
            "sentiment_score": result.sentiment_score,
            "sentiment_label": result.sentiment_label,
            "confidence": result.confidence,
            "key_themes": json.dumps(result.key_themes),
            "model_used": model,
            "input_tokens": usage["input_tokens"],
            "output_tokens": usage["output_tokens"],
            "estimated_cost_usd": cost_usd,
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    )


def analyze_company_news(
    conn, company_id: int, ticker: str, company_name: str, sector: str | None
) -> NewsAnalysisResult | None:
    """Returns the analysis result, or None if skipped (no news, or already fresh)."""
    settings = load_llm_settings()
    articles = get_recent_articles(conn, company_id, settings["max_news_items_per_company"])
    if not articles:
        return None

    article_ids = [a["id"] for a in articles]
    batch_hash = compute_article_batch_hash(article_ids)
    if not is_analysis_needed(conn, company_id, batch_hash, settings["staleness_days"]):
        return None  # already analyzed this exact article set recently — skip the API call

    truncated = [
        {
            "title": a["title"],
            "published_at": a["published_at"],
            "summary_snippet": (a["summary_snippet"] or "")[
                : settings["max_summary_chars_per_article"]
            ],
        }
        for a in articles
    ]
    user_prompt = build_user_prompt(company_name, ticker, sector, truncated)
    result, usage = analyze_news(user_prompt, model=settings["model_batch"])
    cost = estimate_cost_usd(usage, settings["model_batch"])
    persist_analysis(conn, company_id, batch_hash, article_ids, result, usage, settings["model_batch"], cost)
    return result
