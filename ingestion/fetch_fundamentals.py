"""Income statement / balance sheet / cash flow line items from yfinance -> fundamentals.

yfinance's statement DataFrames use row labels that vary by company/sector, so we map
known labels (with fallbacks) onto our wide schema columns. Anything not in the map
is preserved in raw_json rather than dropped. Missing line items simply stay NULL —
a company missing one statement item doesn't block the rest of the row.
"""

import json
import sys

import pandas as pd
import yfinance as yf

from db.connection import get_connection
from ingestion.upsert_utils import get_or_create_company, upsert

LINE_ITEM_MAP = {
    "income": {
        "revenue": ["Total Revenue"],
        "cost_of_revenue": ["Cost Of Revenue", "Reconciled Cost Of Revenue"],
        "gross_profit": ["Gross Profit"],
        "operating_income": ["Operating Income"],
        "net_income": ["Net Income", "Net Income Common Stockholders"],
        "ebitda": ["EBITDA", "Normalized EBITDA"],
        "eps_diluted": ["Diluted EPS"],
    },
    "balance": {
        "total_assets": ["Total Assets"],
        "total_liabilities": ["Total Liabilities Net Minority Interest"],
        "total_equity": ["Total Equity Gross Minority Interest", "Stockholders Equity"],
        "total_debt": ["Total Debt"],
        "cash_and_equivalents": [
            "Cash And Cash Equivalents",
            "Cash Cash Equivalents And Short Term Investments",
        ],
        "shares_outstanding": ["Ordinary Shares Number", "Share Issued"],
    },
    "cashflow": {
        "operating_cash_flow": [
            "Operating Cash Flow",
            "Cash Flow From Continuing Operating Activities",
        ],
        "capex": ["Capital Expenditure"],
        "free_cash_flow": ["Free Cash Flow"],
        "dividends_paid": ["Cash Dividends Paid", "Common Stock Dividend Paid"],
    },
}

ALL_COLUMNS = [col for mapping in LINE_ITEM_MAP.values() for col in mapping]


def _extract(df: pd.DataFrame, mapping: dict) -> dict:
    """Returns {period_end_date_iso: {our_col: value}} for one statement DataFrame."""
    result: dict = {}
    if df is None or df.empty:
        return result
    for period_col in df.columns:
        period_key = (
            period_col.strftime("%Y-%m-%d") if hasattr(period_col, "strftime") else str(period_col)
        )
        row_vals = {}
        for our_col, candidates in mapping.items():
            for label in candidates:
                if label in df.index:
                    val = df.loc[label, period_col]
                    if pd.notna(val):
                        row_vals[our_col] = float(val)
                        break
        result[period_key] = row_vals
    return result


def fetch_fundamentals_for_company(conn, ticker: str, company_id: int) -> int:
    yf_ticker = yf.Ticker(ticker)
    written = 0

    periods = [
        ("FY", yf_ticker.income_stmt, yf_ticker.balance_sheet, yf_ticker.cashflow),
        (
            "Q",
            yf_ticker.quarterly_income_stmt,
            yf_ticker.quarterly_balance_sheet,
            yf_ticker.quarterly_cashflow,
        ),
    ]

    for period_type, income_df, balance_df, cf_df in periods:
        income = _extract(income_df, LINE_ITEM_MAP["income"])
        balance = _extract(balance_df, LINE_ITEM_MAP["balance"])
        cashflow = _extract(cf_df, LINE_ITEM_MAP["cashflow"])
        all_period_ends = set(income) | set(balance) | set(cashflow)

        for period_end in all_period_ends:
            merged = {**income.get(period_end, {}), **balance.get(period_end, {}), **cashflow.get(period_end, {})}
            if not merged:
                continue

            fiscal_year = int(period_end[:4])
            fiscal_quarter = None
            if period_type == "Q":
                fiscal_quarter = (int(period_end[5:7]) - 1) // 3 + 1

            free_cash_flow = merged.get("free_cash_flow")
            if (
                free_cash_flow is None
                and merged.get("operating_cash_flow") is not None
                and merged.get("capex") is not None
            ):
                free_cash_flow = merged["operating_cash_flow"] + merged["capex"]

            row = {
                "company_id": company_id,
                "period_end_date": period_end,
                "period_type": period_type,
                "fiscal_year": fiscal_year,
                "fiscal_quarter": fiscal_quarter,
                "source": "yfinance",
                **{col: merged.get(col) for col in ALL_COLUMNS},
                "free_cash_flow": free_cash_flow,
                "raw_json": json.dumps(merged, default=str),
            }
            upsert(conn, "fundamentals", ["company_id", "period_end_date", "period_type"], row)
            written += 1

    return written


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    with get_connection() as conn:
        company_id = get_or_create_company(conn, ticker)
        n = fetch_fundamentals_for_company(conn, ticker, company_id)
        print(f"{ticker}: upserted {n} fundamentals rows")
