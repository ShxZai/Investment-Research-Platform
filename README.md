# Investment Research Platform

An end-to-end investment research tool: SQL-backed fundamentals + market data +
news, Claude-powered news analysis (summaries, risks, opportunities, sentiment),
a proprietary blended company score, and a Streamlit dashboard for comparison
and AI-assisted research.

See [PLAN.md](./PLAN.md) for the full architecture and design rationale.

## Setup

1. **Install Python 3.11+** if you don't already have it (python.org — check
   "Add python.exe to PATH" during install on Windows).

2. **Install dependencies:**
   ```
   pip install -e ".[dev]"
   ```

3. **Configure your API key** (optional for ingestion/scoring, required for
   LLM analysis and the AI Research Assistant page):
   ```
   copy .env.example .env
   ```
   Then add your key from https://console.anthropic.com to `.env`.

## Run order

```
python scripts/init_db.py          # create the SQLite database
python scripts/run_ingestion.py    # pull market data, fundamentals, key stats, news
python scripts/run_llm_analysis.py # AI news analysis (needs ANTHROPIC_API_KEY)
python scripts/run_scoring.py      # compute the proprietary company score
streamlit run dashboard/Home.py    # launch the dashboard
```

`run_ingestion.py` and `run_scoring.py` work without an API key. Only
`run_llm_analysis.py` and the dashboard's AI Research Assistant page need one.

## Tests

```
pytest
```

## Customizing

- **Watchlist**: edit `config/watchlist.yaml` (ticker, sector, industry per company).
- **Scoring weights**: edit `config/scoring_weights.yaml` — category weights,
  quant/sentiment blend, risk penalties, and per-metric bands are all config-driven.
- **LLM settings**: edit `config/llm_settings.yaml` — model choice, article/token
  limits, staleness window, cost budget guard.

## Project layout

See the "Repository Structure" section of [PLAN.md](./PLAN.md).
