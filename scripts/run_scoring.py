"""Recomputes company_scores. Inserts a new row per company (never updates),
so score history is preserved and can be tracked over time.

Usage: python scripts/run_scoring.py [--ticker AAPL]
"""

import argparse

from config.loader import load_scoring_weights, load_watchlist
from db.connection import get_connection
from scoring.score_engine import score_company


def run_scoring(ticker: str | None = None) -> None:
    weights_config = load_scoring_weights()
    tickers = [ticker] if ticker else [entry["ticker"] for entry in load_watchlist()]

    results = []
    for t in tickers:
        with get_connection() as conn:
            company = conn.execute("SELECT id FROM companies WHERE ticker = ?", (t,)).fetchone()
            if company is None:
                print(f"{t}: skipped (not ingested yet)")
                continue
            row = score_company(conn, company["id"], weights_config)
        if row is None:
            print(f"{t}: skipped (no fundamentals yet)")
        else:
            results.append((t, row["final_score"]))
            print(f"{t}: final_score={row['final_score']:.1f} (quant={row['quant_score']:.1f}, "
                  f"sentiment={row['sentiment_score']}, risk_penalty={row['risk_penalty']})")

    if results:
        print("\n--- Ranked ---")
        for t, score in sorted(results, key=lambda x: x[1], reverse=True):
            print(f"  {score:5.1f}  {t}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticker", default=None, help="Score a single ticker instead of the whole watchlist")
    args = parser.parse_args()
    run_scoring(args.ticker)
