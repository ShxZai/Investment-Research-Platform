-- Investment Research Platform — SQLite schema
-- Source of truth for table structure. See PLAN.md for design rationale.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS companies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker          TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    sector          TEXT,
    industry        TEXT,
    exchange        TEXT,
    currency        TEXT DEFAULT 'USD',
    cik             TEXT,
    is_active       INTEGER NOT NULL DEFAULT 1,
    added_at        TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_companies_ticker ON companies(ticker);

CREATE TABLE IF NOT EXISTS market_data (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id      INTEGER NOT NULL REFERENCES companies(id),
    date            TEXT NOT NULL,
    open            REAL,
    high            REAL,
    low             REAL,
    close           REAL,
    adj_close       REAL,
    volume          INTEGER,
    UNIQUE(company_id, date)
);
CREATE INDEX IF NOT EXISTS idx_market_data_company_date ON market_data(company_id, date);

CREATE TABLE IF NOT EXISTS key_stats_snapshots (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id          INTEGER NOT NULL REFERENCES companies(id),
    snapshot_date       TEXT NOT NULL,
    market_cap          REAL,
    pe_ratio            REAL,
    forward_pe          REAL,
    pb_ratio            REAL,
    ev_ebitda           REAL,
    dividend_yield      REAL,
    beta                REAL,
    fifty_two_week_high REAL,
    fifty_two_week_low  REAL,
    raw_json            TEXT,
    UNIQUE(company_id, snapshot_date)
);
CREATE INDEX IF NOT EXISTS idx_key_stats_company_date ON key_stats_snapshots(company_id, snapshot_date);

CREATE TABLE IF NOT EXISTS fundamentals (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id            INTEGER NOT NULL REFERENCES companies(id),
    period_end_date       TEXT NOT NULL,
    period_type           TEXT NOT NULL CHECK(period_type IN ('FY', 'Q')),
    fiscal_year            INTEGER NOT NULL,
    fiscal_quarter        INTEGER,
    source                TEXT NOT NULL DEFAULT 'yfinance',

    -- income statement
    revenue               REAL,
    cost_of_revenue       REAL,
    gross_profit          REAL,
    operating_income      REAL,
    net_income            REAL,
    ebitda                REAL,
    eps_diluted           REAL,

    -- balance sheet
    total_assets          REAL,
    total_liabilities     REAL,
    total_equity          REAL,
    total_debt            REAL,
    cash_and_equivalents  REAL,
    shares_outstanding    REAL,

    -- cash flow
    operating_cash_flow   REAL,
    capex                 REAL,
    free_cash_flow        REAL,
    dividends_paid        REAL,

    raw_json              TEXT,
    created_at            TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at            TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(company_id, period_end_date, period_type)
);
CREATE INDEX IF NOT EXISTS idx_fundamentals_company_period ON fundamentals(company_id, period_end_date DESC);

CREATE TABLE IF NOT EXISTS news_articles (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id          INTEGER NOT NULL REFERENCES companies(id),
    article_hash        TEXT NOT NULL UNIQUE,
    title               TEXT NOT NULL,
    publisher           TEXT,
    url                 TEXT,
    published_at        TEXT,
    summary_snippet     TEXT,
    raw_json            TEXT,
    fetched_at          TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_news_company_published ON news_articles(company_id, published_at DESC);

CREATE TABLE IF NOT EXISTS llm_news_analysis (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id           INTEGER NOT NULL REFERENCES companies(id),
    article_batch_hash   TEXT NOT NULL,
    source_article_ids   TEXT NOT NULL,   -- JSON array of news_articles.id
    summary              TEXT,
    risks                TEXT,            -- JSON array of {description, category, severity}
    opportunities        TEXT,            -- JSON array of {description, category, potential_impact}
    sentiment_score       REAL,           -- -1.0 to 1.0
    sentiment_label       TEXT,
    confidence            REAL,           -- 0.0 to 1.0
    key_themes            TEXT,           -- JSON array of strings
    model_used            TEXT,
    input_tokens           INTEGER,
    output_tokens          INTEGER,
    estimated_cost_usd     REAL,
    created_at            TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(company_id, article_batch_hash)
);
CREATE INDEX IF NOT EXISTS idx_llm_analysis_company_created ON llm_news_analysis(company_id, created_at DESC);

-- Append-only: never UPDATEd, so score history is preserved. "Latest score"
-- is derived via MAX(computed_at) per company_id.
CREATE TABLE IF NOT EXISTS company_scores (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id            INTEGER NOT NULL REFERENCES companies(id),
    computed_at           TEXT NOT NULL DEFAULT (datetime('now')),
    weights_config_hash   TEXT NOT NULL,
    quant_score            REAL NOT NULL,   -- 0-100
    sentiment_score        REAL,            -- 0-100
    risk_flag_count        INTEGER DEFAULT 0,
    risk_penalty           REAL DEFAULT 0,
    final_score            REAL NOT NULL,   -- 0-100, clipped
    component_breakdown    TEXT,            -- JSON, for explainability
    fundamentals_id        INTEGER REFERENCES fundamentals(id),
    llm_analysis_id         INTEGER REFERENCES llm_news_analysis(id)
);
CREATE INDEX IF NOT EXISTS idx_company_scores_company_computed ON company_scores(company_id, computed_at DESC);
