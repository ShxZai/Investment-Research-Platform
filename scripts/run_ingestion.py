"""Loops over config/watchlist.yaml, pulling market data, fundamentals (yfinance +
EDGAR supplement), key stats, and news for every company. Each ticker/data-type is
isolated in its own try/except so one company's failure doesn't abort the run —
failures are collected and reported in a summary at the end.

Usage: python scripts/run_ingestion.py
"""

import time

from config.loader import load_watchlist
from db.connection import get_connection
from db.init_db import init_db
from ingestion.edgar_client import supplement_fundamentals_from_edgar
from ingestion.fetch_fundamentals import fetch_fundamentals_for_company
from ingestion.fetch_key_stats import fetch_key_stats_for_company
from ingestion.fetch_market_data import fetch_market_data_for_company
from ingestion.fetch_news import fetch_news_for_company
from ingestion.upsert_utils import get_or_create_company

TICKER_DELAY_SECONDS = 1.0  # light throttling against yfinance's unofficial endpoints


def run_ingestion() -> None:
    init_db()
    watchlist = load_watchlist()

    results: dict[str, list[str]] = {}

    for entry in watchlist:
        ticker = entry["ticker"]
        step_errors: list[str] = []

        with get_connection() as conn:
            company_id = get_or_create_company(
                conn, ticker, sector=entry.get("sector"), industry=entry.get("industry")
            )

        steps = [
            ("market_data", fetch_market_data_for_company),
            ("key_stats", fetch_key_stats_for_company),
            ("fundamentals", fetch_fundamentals_for_company),
            ("news", fetch_news_for_company),
        ]
        for step_name, fn in steps:
            try:
                with get_connection() as conn:
                    fn(conn, ticker, company_id)
            except Exception as exc:  # noqa: BLE001 — isolate failures per step/ticker
                step_errors.append(f"{step_name}: {exc}")

        try:
            with get_connection() as conn:
                supplement_fundamentals_from_edgar(conn, ticker, company_id)
        except Exception as exc:  # noqa: BLE001
            step_errors.append(f"edgar: {exc}")

        results[ticker] = step_errors
        status = "OK" if not step_errors else f"{len(step_errors)} issue(s)"
        print(f"{ticker}: {status}")
        time.sleep(TICKER_DELAY_SECONDS)

    print("\n--- Ingestion summary ---")
    ok_count = sum(1 for errs in results.values() if not errs)
    print(f"{ok_count}/{len(results)} companies fully clean")
    for ticker, errs in results.items():
        for err in errs:
            print(f"  {ticker} - {err}")


if __name__ == "__main__":
    run_ingestion()
