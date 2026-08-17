"""Runs the combined news-analysis call for every company in the watchlist that
has new or stale-enough article coverage. Skips companies whose analysis is
already fresh (see analysis/cache.py) — that idempotency check, not batching,
is the main cost control for this workload.

Usage: python scripts/run_llm_analysis.py
"""

from analysis.news_summarizer import analyze_company_news
from config.loader import load_watchlist
from db.connection import get_connection


def run_llm_analysis() -> None:
    watchlist = load_watchlist()
    analyzed, skipped, failed = 0, 0, []

    for entry in watchlist:
        ticker = entry["ticker"]
        with get_connection() as conn:
            company = conn.execute(
                "SELECT id, name, sector FROM companies WHERE ticker = ?", (ticker,)
            ).fetchone()
            if company is None:
                skipped += 1
                print(f"{ticker}: skipped (not ingested yet — run scripts/run_ingestion.py first)")
                continue

            try:
                result = analyze_company_news(
                    conn, company["id"], ticker, company["name"], company["sector"]
                )
            except Exception as exc:  # noqa: BLE001 — isolate failures per company
                failed.append(f"{ticker}: {exc}")
                print(f"{ticker}: FAILED ({exc})")
                continue

        if result is None:
            skipped += 1
            print(f"{ticker}: skipped (no news, or already analyzed and still fresh)")
        else:
            analyzed += 1
            print(f"{ticker}: analyzed — sentiment={result.sentiment_label} ({result.sentiment_score:+.2f})")

    print("\n--- LLM analysis summary ---")
    print(f"{analyzed} analyzed, {skipped} skipped, {len(failed)} failed")
    for err in failed:
        print(f"  {err}")


if __name__ == "__main__":
    run_llm_analysis()
