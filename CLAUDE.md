# Investment Research Platform

Full architecture/design plan: see [PLAN.md](./PLAN.md) — read it at the start of any new session before making changes.

## Quick orientation
- Greenfield Python project: SQL (SQLite) + yfinance/SEC EDGAR data ingestion + Anthropic Claude analysis + Streamlit dashboard + a proprietary company-scoring framework.
- Curated watchlist of ~15-30 companies (`config/watchlist.yaml`), not arbitrary ticker lookup.
- Claude Haiku 4.5 (`claude-haiku-4-5-20251001`) for batch news analysis (synchronous calls, one per company — cost control is the article-batch-hash idempotency check in `analysis/cache.py`, not the Batches API), Claude Sonnet 5 for the live dashboard Q&A page only.
- `ANTHROPIC_API_KEY` must be set in `.env` — nothing in `analysis/` or the AI Research Assistant dashboard page works without it; everything else (ingestion, scoring, the other 3 dashboard pages) works with no API key.
- Build order and milestones are in PLAN.md's "Build Order" section — follow that sequence rather than jumping to the dashboard first.

## Status
2026-08-08: Executed end-to-end for the first time. Python 3.13.15 confirmed installed;
`pip install -e ".[dev]"` succeeded. `pytest` — 10/10 pass (one test had a bad assertion,
`test_final_score_blends_and_clips` expected clipping at a risk_penalty too small to
actually drive the blend negative; fixed the test, not the implementation).

DB initialized, full ingestion run for all 24 watchlist tickers (market data, key stats,
fundamentals via yfinance, news) — all clean. EDGAR supplement step initially failed
100% (`403 Forbidden` on every ticker) because `ingestion/edgar_client.py`'s `USER_AGENT`
still had the literal placeholder text `set-your-email-here`, which SEC's fair-access
policy rejects; fixed to a real contact email and re-ran — all 24 tickers supplemented
successfully (60-130+ EDGAR-filled fundamentals rows each). `run_scoring.py` produced
sane rankings across all 24 companies (GOOGL highest at 78.2, UNH lowest at 38.3).

A real `ANTHROPIC_API_KEY` was added to `.env` later the same session. Smoke-tested
`analysis/llm_client.py`'s `analyze_news()` on AAPL first (confirmed `messages.parse(
output_format=...)` behaves exactly as current SDK docs describe — no surprises there,
the open question from the previous status entry is resolved) and confirmed the
cache/idempotency check in `analysis/cache.py` correctly skips a second call for the
same article batch. Then ran `scripts/run_llm_analysis.py` for the full watchlist: 23
analyzed + 1 skipped (AAPL, already fresh from the smoke test), 0 failures, ~$0.11 total
cost, all sentiment scores in valid range. Re-ran `scripts/run_scoring.py` so
sentiment/risk now feed into every company's `final_score` (GOOGL still tops the
ranking at 65.8; risk penalties pulled every score down noticeably from the
quant-only pass). Verified the AI Research Assistant page's live Sonnet 5 chat with a
real question via Streamlit's `AppTest` — got a grounded, data-backed answer citing the
company's actual flagged risks, no exceptions. Restarted the Streamlit background
process after adding the key (`python-dotenv`'s `load_dotenv()` won't override an
already-set env var, so the dashboard process launched *before* the key existed needed
a restart to pick it up). Dashboard is live at http://localhost:8501 with all 5 pages
and the full LLM pipeline working.

### Known follow-ups
- Widespread `use_container_width` deprecation warnings from Streamlit 1.61.1 (the
  stated removal date of 2025-12-31 has already passed) — not yet broken, but worth
  migrating to `width=` before a future Streamlit upgrade actually drops the param.
- yfinance `LINE_ITEM_MAP` label-mismatch risk (noted in the prior status entry) did not
  materialize during this run — fundamentals populated cleanly for all 24 tickers.
- Monthly cost budget guardrail in `config/llm_settings.yaml` is $15; a single full-batch
  run costs ~$0.11, so there's a lot of headroom for repeated runs during dev.
