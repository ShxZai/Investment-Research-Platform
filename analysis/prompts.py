"""Prompt builders for the combined news-analysis call. The system prompt is
identical across every company in a run — kept as one static string so it can
be marked cache_control="ephemeral" and reused across per-company calls."""

SYSTEM_PROMPT = """\
You are a financial research analyst assistant for an internal company-screening tool. \
Given recent news headlines and summaries for one company, produce a structured analysis: \
a brief synthesis, concrete risks, concrete opportunities, and a sentiment score reflecting \
near-term investor sentiment implied by the news (not your own opinion of the company's \
long-term prospects).

Be specific and grounded in the provided articles only. If articles are sparse or stale, \
reflect that in a lower confidence score rather than inventing detail. Do not speculate \
beyond what the news supports."""


def build_user_prompt(
    company_name: str, ticker: str, sector: str | None, articles: list[dict]
) -> str:
    """articles: list of {"title", "published_at", "summary_snippet"} dicts, most recent first."""
    lines = [f"Company: {company_name} ({ticker}), sector: {sector or 'unknown'}", ""]
    lines.append(f"Recent news ({len(articles)} articles, most recent first):")
    for i, article in enumerate(articles, start=1):
        published = article.get("published_at") or "date unknown"
        title = article.get("title") or "(untitled)"
        snippet = article.get("summary_snippet") or ""
        lines.append(f"{i}. [{published}] {title}")
        if snippet:
            lines.append(f"   {snippet}")
    return "\n".join(lines)
