"""Point-in-time valuation/quote metrics from yfinance .info -> key_stats_snapshots.
One row per company per day (idempotent upsert on company_id + snapshot_date)."""

import json
import sys
from datetime import date

import yfinance as yf

from db.connection import get_connection
from ingestion.upsert_utils import get_or_create_company, upsert


def fetch_key_stats_for_company(conn, ticker: str, company_id: int) -> dict:
    info = yf.Ticker(ticker).info or {}

    upsert(
        conn,
        "key_stats_snapshots",
        ["company_id", "snapshot_date"],
        {
            "company_id": company_id,
            "snapshot_date": date.today().isoformat(),
            "market_cap": info.get("marketCap"),
            "pe_ratio": info.get("trailingPE"),
            "forward_pe": info.get("forwardPE"),
            "pb_ratio": info.get("priceToBook"),
            "ev_ebitda": info.get("enterpriseToEbitda"),
            "dividend_yield": info.get("dividendYield"),
            "beta": info.get("beta"),
            "fifty_two_week_high": info.get("fiftyTwoWeekHigh"),
            "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
            "raw_json": json.dumps(info, default=str),
        },
    )
    # .info carries the real company name/sector/industry — refresh the
    # companies row so it's not left with the ticker as a name placeholder.
    get_or_create_company(
        conn,
        ticker,
        sector=info.get("sector"),
        industry=info.get("industry"),
        name=info.get("longName") or info.get("shortName"),
    )
    return info


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    with get_connection() as conn:
        company_id = get_or_create_company(conn, ticker)
        info = fetch_key_stats_for_company(conn, ticker, company_id)
        print(f"{ticker}: upserted key_stats_snapshots row (market_cap={info.get('marketCap')})")
