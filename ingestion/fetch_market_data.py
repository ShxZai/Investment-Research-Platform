"""Daily OHLCV price history from yfinance -> market_data.

First run per ticker does a longer backfill; subsequent runs only pull since
the last stored date, since upsert makes re-fetching a small overlap cheap and safe.
"""

import sys
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

from db.connection import get_connection
from ingestion.upsert_utils import get_or_create_company, upsert

BACKFILL_PERIOD = "5y"
OVERLAP_DAYS = 3  # re-pull a few trailing days in case of late-settling adjustments


def fetch_market_data_for_company(conn, ticker: str, company_id: int) -> int:
    last_date_row = conn.execute(
        "SELECT MAX(date) AS d FROM market_data WHERE company_id = ?", (company_id,)
    ).fetchone()
    last_date = last_date_row["d"] if last_date_row else None

    yf_ticker = yf.Ticker(ticker)
    if last_date is None:
        hist = yf_ticker.history(period=BACKFILL_PERIOD, interval="1d", auto_adjust=False)
    else:
        start = (
            datetime.fromisoformat(last_date) - timedelta(days=OVERLAP_DAYS)
        ).date().isoformat()
        hist = yf_ticker.history(start=start, interval="1d", auto_adjust=False)

    if hist.empty:
        return 0

    def _val(x):
        return float(x) if pd.notna(x) else None

    rows_written = 0
    for date, row in hist.iterrows():
        upsert(
            conn,
            "market_data",
            ["company_id", "date"],
            {
                "company_id": company_id,
                "date": date.strftime("%Y-%m-%d"),
                "open": _val(row.get("Open")),
                "high": _val(row.get("High")),
                "low": _val(row.get("Low")),
                "close": _val(row.get("Close")),
                "adj_close": _val(row.get("Adj Close")),
                "volume": int(row["Volume"]) if pd.notna(row.get("Volume")) else None,
            },
        )
        rows_written += 1
    return rows_written


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    with get_connection() as conn:
        company_id = get_or_create_company(conn, ticker)
        n = fetch_market_data_for_company(conn, ticker, company_id)
        print(f"{ticker}: upserted {n} market_data rows")
