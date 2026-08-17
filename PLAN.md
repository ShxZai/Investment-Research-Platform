# Investment Research Platform — Architecture Plan

## Context

The goal is an end-to-end investment research platform — a portfolio-grade demo of the kind of screening tool a large investment firm might use to decide which companies to invest in or do business with. It combines:
- A SQL database of company fundamentals, market data, and sentiment insights across multiple firms
- Python + an LLM (Anthropic Claude) that summarizes financial news and extracts business risks/opportunities
- An interactive Streamlit dashboard for company comparison and AI-assisted research
- A proprietary scoring framework blending quantitative metrics and qualitative sentiment into one investment score per company

It should be genuinely functional and professional-looking, but doesn't need enterprise auth/scale/security — this is a rudimentary but real working system, not a mockup.

**Locked-in decisions** (from user Q&A):
- Market/fundamentals data: **yfinance** (free, no key), supplemented by **SEC EDGAR** free XBRL/company-facts API for deeper official-filing fundamentals
- News data: yfinance's built-in `.news` on `Ticker` objects (no extra API/key)
- LLM: **Anthropic Claude API** via the `anthropic` Python SDK, key read from `ANTHROPIC_API_KEY` env var. User needs to sign up at console.anthropic.com and set it in `.env` before the LLM/dashboard-Q&A pieces will run.
- Database: **SQLite**, single local file, schema written so it could move to Postgres later without a rewrite
- Scope: curated watchlist of **~15-30 companies** across a few sectors (tech, healthcare, financials, energy, consumer) — not free-form arbitrary ticker lookup in v1
- Dashboard: **Streamlit**

## Repository Structure

```
Investment Research Platform/
├── .env / .env.example           # ANTHROPIC_API_KEY (gitignored / documented template)
├── .gitignore
├── pyproject.toml                # single dependency + tool-config source of truth
├── README.md                     # setup, run order
├── PLAN.md                       # this file
├── CLAUDE.md                     # short pointer + status for future sessions
│
├── data/db/investment_research.db   # SQLite file (gitignored, path via DB_PATH env var)
│
├── config/
│   ├── watchlist.yaml             # curated tickers + sector tags
│   ├── scoring_weights.yaml       # config-driven weights for scoring
│   └── llm_settings.yaml          # model ids, token/cost limits
│
├── db/
│   ├── schema.sql                 # DDL, source of truth
│   ├── connection.py              # get_connection(), PRAGMA foreign_keys=ON
│   └── init_db.py                 # creates DB from schema.sql if missing
│
├── ingestion/
│   ├── edgar_client.py            # SEC EDGAR XBRL companyfacts + ticker→CIK lookup
│   ├── fetch_market_data.py       # yfinance OHLCV history
│   ├── fetch_fundamentals.py      # yfinance statements + EDGAR supplement
│   ├── fetch_key_stats.py         # yfinance .info/.fast_info snapshot
│   ├── fetch_news.py              # yfinance .news
│   └── upsert_utils.py            # shared idempotent upsert helper
│
├── analysis/
│   ├── llm_client.py              # Anthropic client wrapper (shared with dashboard Q&A)
│   ├── schemas.py                 # Pydantic NewsAnalysisResult, RiskItem, OpportunityItem
│   ├── prompts.py                 # prompt template builders
│   ├── news_summarizer.py         # fetch pending news → build prompt → call LLM → parse
│   └── cache.py                   # content-hash idempotency check (avoid re-summarizing)
│
├── scoring/
│   ├── metrics.py                 # pure ratio functions (pe_ratio, roe, etc.)
│   └── score_engine.py            # pure, DB-agnostic blended scoring formula
│
├── dashboard/
│   ├── Home.py                    # Streamlit multipage entrypoint
│   ├── pages/
│   │   ├── 1_Company_Overview.py
│   │   ├── 2_Compare_Companies.py
│   │   ├── 3_AI_Research_Assistant.py
│   │   └── 4_Watchlist_Screener.py
│   └── components/
│       ├── db_queries.py          # st.cache_data-wrapped read functions
│       └── charts.py
│
├── scripts/
│   ├── init_db.py
│   ├── run_ingestion.py           # loops watchlist → market data + fundamentals + news + key stats
│   ├── run_llm_analysis.py        # batch news analysis over companies with new articles
│   └── run_scoring.py             # recompute company_scores (whole watchlist or --ticker X)
│
└── tests/
    ├── test_scoring.py
    └── test_ingestion_upsert.py
```

`pyproject.toml` is the single dependency source (`anthropic`, `yfinance`, `streamlit`, `pandas`, `pydantic`, `python-dotenv`, `pyyaml`, `plotly`, `requests`, plus `pytest`/`ruff` for dev). `pip install -e .` sets everything up.

## Database Schema (SQLite)

Design goals: portable to Postgres later (plain types, JSON as `TEXT`, no SQLite-only features beyond upsert syntax which Postgres also supports), and indexed for the two core query patterns — "compare N companies" and "rank watchlist by score."

- **`companies`** — `id, ticker (unique), name, sector, industry, exchange, currency, cik, is_active, added_at, updated_at`
- **`market_data`** — daily OHLCV: `id, company_id FK, date, open, high, low, close, adj_close, volume`, `UNIQUE(company_id, date)`, indexed on `(company_id, date)`
- **`key_stats_snapshots`** — point-in-time valuation metrics: `id, company_id FK, snapshot_date, market_cap, pe_ratio, forward_pe, pb_ratio, ev_ebitda, dividend_yield, beta, 52wk high/low, raw_json`, `UNIQUE(company_id, snapshot_date)`
- **`fundamentals`** — wide schema, one row per company per reporting period (chosen over EAV because scoring needs many ratios per period in a single row scan): `id, company_id FK, period_end_date, period_type (FY/Q), fiscal_year, fiscal_quarter, source`, income statement columns (`revenue, cost_of_revenue, gross_profit, operating_income, net_income, ebitda, eps_diluted`), balance sheet columns (`total_assets, total_liabilities, total_equity, total_debt, cash_and_equivalents, shares_outstanding`), cash flow columns (`operating_cash_flow, capex, free_cash_flow, dividends_paid`), `raw_json` for unmapped line items, `UNIQUE(company_id, period_end_date, period_type)`, indexed on `(company_id, period_end_date DESC)`
- **`news_articles`** — raw articles: `id, company_id FK, article_hash (unique, sha256 dedup key), title, publisher, url, published_at, summary_snippet, raw_json, fetched_at`, indexed on `(company_id, published_at DESC)`
- **`llm_news_analysis`** — one row per analyzed news batch: `id, company_id FK, article_batch_hash, source_article_ids (JSON array), summary, risks (JSON), opportunities (JSON), sentiment_score (-1..1), sentiment_label, confidence (0..1), key_themes (JSON), model_used, input_tokens, output_tokens, estimated_cost_usd, created_at`, `UNIQUE(company_id, article_batch_hash)`, indexed on `(company_id, created_at DESC)`
- **`company_scores`** — append-only, versioned (never overwritten, so history is preserved): `id, company_id FK, computed_at, weights_config_hash, quant_score, sentiment_score, risk_flag_count, risk_penalty, final_score (0-100), component_breakdown (JSON, for explainability), fundamentals_id FK, llm_analysis_id FK`, indexed on `(company_id, computed_at DESC)`. "Latest score" is derived via `MAX(computed_at)` per company — cheap with the index.

**Postgres migration path**: `AUTOINCREMENT`→`SERIAL`, ISO-string datetimes→`TIMESTAMPTZ`, `TEXT` JSON→`JSONB` (no app changes needed since Python always (de)serializes), `INSERT...ON CONFLICT DO UPDATE` already Postgres-compatible.

## Data Ingestion Pipeline

- **Market data**: `yf.Ticker(ticker).history()` — full backfill (`period="5y"`) on first run per ticker, incremental (`period="5d"`) after, upserted so re-runs are cheap and safe.
- **Fundamentals**: yfinance annual/quarterly income/balance/cashflow statements mapped to the wide schema via a `LINE_ITEM_MAP` (row labels vary by company/sector); unmapped items land in `raw_json`. EDGAR company-facts API supplements only columns still `NULL` after yfinance — never overwrites a valid yfinance value. EDGAR calls need a real `User-Agent` string (SEC fair-access policy) and conservative rate limiting.
- **Key stats**: `.fast_info`/`.info` → one snapshot row per company per day.
- **News**: `.news` → dedup via `article_hash`, `INSERT OR IGNORE` (articles are immutable once captured).
- **Refresh cadence**: market data + key stats daily, news daily (or a few times/day, since it's a rolling recent window), fundamentals weekly (idempotent no-op if no new filing).
- **Resilience**: per-ticker/per-data-type try/except isolation — one company's failure is logged and skipped, not fatal to the run. `scripts/run_ingestion.py` prints a success/failure summary.
- **Idempotency**: all modules share `ingestion/upsert_utils.py`'s `INSERT ... ON CONFLICT DO UPDATE` helper — re-running ingestion never duplicates rows, it refreshes them in place.

## LLM Analysis Layer (`analysis/`)

- One **combined structured-output call per company** (not three separate calls) — a single request to Claude, using a Pydantic schema (`NewsAnalysisResult`: `summary`, `risks: List[RiskItem{description, category, severity}]`, `opportunities: List[OpportunityItem{description, category, potential_impact}]`, `sentiment_score (-1..1)`, `sentiment_label`, `confidence (0..1)`, `key_themes`) parsed directly into a typed object.
- **Model tiering**: **Claude Haiku 4.5** for the scheduled batch analysis job (cheap, fast, sufficient for structured extraction), **Claude Sonnet 5** only for the live interactive dashboard Q&A page, configured in `config/llm_settings.yaml`.
- **Idempotency is the primary cost control** — before calling the API at all, compute a content hash of the article batch (sorted article IDs/URLs) and check `llm_news_analysis` for an existing fresh row (`analysis/cache.py`). Skip the call entirely if one exists; only re-run when new articles arrived or a staleness window (e.g. 3-7 days) has passed.
- **Prompt caching**: mark the shared system prompt (identical across every company in a run) as cacheable so repeated per-company calls in the same run don't repay its fixed cost.
- **Batch processing**: the scheduled/nightly run (`scripts/run_llm_analysis.py`) uses the Anthropic Batches API (50% discount on both input and output tokens) since it isn't latency-sensitive; poll for completion and upsert results keyed by company.
- **Input bounding**: cap news items per company (e.g. top 10 most recent) and truncate each summary snippet (e.g. ~500 chars) so token cost per call stays bounded.
- **Cost visibility**: every call logs `input_tokens`, `output_tokens`, `estimated_cost_usd` into `llm_news_analysis` so real per-run spend is inspectable.
- **Error handling**: distinguish retryable (rate limit) from non-retryable (bad request) errors via the SDK's exception types; if a response looks truncated (`stop_reason == "max_tokens"`), retry once with a higher budget rather than silently storing malformed JSON.

### Current Anthropic pricing reference (as of 2026-08-07, verify at build time)
| Model | Standard in/out per MTok | Batch API in/out per MTok |
|---|---|---|
| Claude Haiku 4.5 | $1 / $5 | $0.50 / $2.50 |
| Claude Sonnet 5 (intro, through 2026-08-31) | $2 / $10 | $1 / $5 |
| Claude Sonnet 5 (from 2026-09-01) | $3 / $15 | $1.50 / $7.50 |

Prompt cache reads cost 0.1x base input price; cache writes cost 1.25x (5-min) or 2x (1-hour) base input price. Batch and caching discounts stack.

## Proprietary Scoring Framework (`scoring/`)

Pure Python, independently testable — no DB or Streamlit coupling in the core formulas.

- **`scoring/metrics.py`** — pure functions computing ratios from a `fundamentals` row + latest `key_stats_snapshots` row (`pe_ratio, pb_ratio, ev_ebitda, revenue_growth_yoy, eps_growth_yoy, gross/operating/net_margin, roe, roa, debt_to_equity, current_ratio, free_cash_flow_margin`), each returning `None` on missing inputs rather than raising.
- **`scoring/score_engine.py`**:
  - `compute_quant_subscore` — maps each metric to a 0-100 band via thresholds in `config/scoring_weights.yaml`, combines via configured category weights (valuation/growth/profitability/leverage). Missing metrics are excluded and remaining category weights renormalized (not defaulted to 0), so an incomplete filing isn't unfairly punished — breakdown flags which categories had missing data.
  - `compute_sentiment_subscore` — maps LLM `sentiment_score (-1..1)` to 0-100, blended toward neutral proportional to `1 - confidence` so low-confidence analyses don't swing the score hard.
  - `compute_risk_penalty` — sums per-severity penalty points (from config) across the LLM-extracted risks, capped at a configured max.
  - `compute_final_score` — `blended = quant_weight*quant + sentiment_weight*sentiment - risk_penalty`, clipped to `[0, 100]`.
  - `score_company(company_id, conn)` — orchestrator: pulls latest inputs, calls the pure functions, **inserts** (never updates) a new `company_scores` row — this versioning is what lets scores be recomputed over time without losing history.
- **`config/scoring_weights.yaml`** — all weights and metric-band thresholds live here, config-driven and tunable without touching code.
- **Testability**: `tests/test_scoring.py` feeds fixed metric dicts (all-excellent → near 100, all-poor → near 0, missing metrics → renormalize without crashing) against a test weights fixture, no DB needed. `scripts/run_scoring.py [--ticker X]` runs it against real data.

## Streamlit Dashboard (`dashboard/`)

Native Streamlit multipage app (`dashboard/Home.py` + numbered `pages/`).

1. **Company Overview** — price chart, latest key-stats tiles, fundamentals table (last several periods), score gauge + `component_breakdown` bar chart, latest LLM summary/risks/opportunities/sentiment, linked source articles.
2. **Compare Companies** — multiselect 2-5 tickers, side-by-side ratio + score table, overlaid normalized price-performance chart, compact sentiment/risk comparison.
3. **AI Research Assistant** — chat UI backed by a live, on-demand call to Claude Sonnet 5 via `analysis/llm_client.py`, with context built from the selected company's latest fundamentals/key-stats/LLM-analysis/score. This is the **only** page making live per-request LLM calls. If `ANTHROPIC_API_KEY` is missing/invalid, show a clear inline setup message instead of an unhandled exception.
4. **Watchlist Screener** — full watchlist ranked by latest `final_score` descending, filterable by sector, risk-flag indicators, row click → Company Overview.

**Caching**: `dashboard/components/db_queries.py` centralizes reads, each wrapped in `st.cache_data(ttl=...)` (15min-1h depending on staleness tolerance); `st.cache_resource` for the DB connection and Anthropic client singletons; a manual "Refresh Data" button clears cache for demo purposes. AI Q&A responses are never cached. Pages 1/2/4 read only precomputed DB data (work even without an API key); page 3 is the sole live-LLM surface.

## Build Order

1. Repo scaffold — `pyproject.toml`, `.env.example`, `.gitignore`, `config/watchlist.yaml` seeded with 2-3 tickers
2. Schema + DB init — `db/schema.sql`, `connection.py`, `init_db.py`; verify tables created
3. Ingestion for one company end-to-end — all four fetch modules against one hardcoded ticker; inspect DB rows
4. Expand to full watchlist — populate `watchlist.yaml` with ~15-30 tickers, add EDGAR client, retry/error isolation, `run_ingestion.py`
5. LLM analysis layer — `analysis/` module + `run_llm_analysis.py`; verify results populate and idempotency holds on re-run
6. Scoring module — `metrics.py`, `score_engine.py`, `scoring_weights.yaml`; unit tests; `run_scoring.py` against real data
7. Dashboard skeleton — Home + Watchlist Screener first (only needs `company_scores`), then Company Overview, then Compare, then AI Research Assistant last (needs a working API key)
8. Polish — empty/error states (no API key, empty watchlist, missing data), README, optional demo-seed script

## Verification Plan

- **DB init**: inspect schema (`sqlite3 ... ".tables"` / `.schema companies`), confirm `PRAGMA foreign_keys=ON`
- **Ingestion, 1-2 tickers**: run fetch modules manually, spot-check a known value (e.g. a close price), re-run and confirm row counts unchanged (proves upsert, not duplication)
- **Full watchlist ingestion**: run `run_ingestion.py`, review per-ticker success/failure summary, confirm a company with unusual financials still gets a row with partial `NULL`s rather than crashing
- **LLM analysis**: run `run_llm_analysis.py`, inspect `llm_news_analysis` for valid JSON and `sentiment_score` in range; re-run immediately and confirm no new rows/cost for the same article batch
- **Scoring unit tests**: `pytest tests/test_scoring.py` — all-excellent/all-poor/missing-metric cases
- **Scoring on real data**: run `run_scoring.py`, sanity-check ranking order, re-run and confirm a new `company_scores` row per company (versioned, not overwritten)
- **Dashboard manual QA**: `streamlit run dashboard/Home.py`, click through all four pages; test AI Research Assistant both with and without a valid API key
- **Caching check**: reload a page twice quickly, confirm no redundant DB hits inside TTL; confirm "Refresh Data" works

### Critical files
- `db/schema.sql` — DDL source of truth
- `config/scoring_weights.yaml` — the tunable weighting scheme for the proprietary score
- `scoring/score_engine.py` — the pure, testable blended scoring formula
- `ingestion/upsert_utils.py` — shared idempotent-upsert helper used by all ingestion modules
- `analysis/cache.py` — the idempotency check that is the main LLM cost control
- `dashboard/components/db_queries.py` — the cached read layer every dashboard page depends on
