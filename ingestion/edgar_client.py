"""SEC EDGAR client: ticker -> CIK lookup and XBRL company-facts fetch, used to
supplement fundamentals with official-filing data. Only ever fills columns that
are still NULL after the yfinance pass — never overwrites a valid yfinance value.

SEC's fair-access policy requires a real identifying User-Agent and asks for
no more than ~10 requests/second; this is a low-volume (~15-30 ticker) workload
so we sleep conservatively between calls rather than trying to hit that ceiling.
"""

import json
import time
from pathlib import Path

import requests

from db.connection import PROJECT_ROOT

USER_AGENT = "Investment Research Platform (educational project; contact: jeanlaw0821@gmail.com)"
HEADERS = {"User-Agent": USER_AGENT}
REQUEST_DELAY_SECONDS = 0.4

TICKER_CIK_CACHE = PROJECT_ROOT / "data" / "cache" / "company_tickers.json"

# our fundamentals column -> candidate us-gaap XBRL tags, in preference order
EDGAR_TAG_MAP = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"],
    "net_income": ["NetIncomeLoss"],
    "operating_income": ["OperatingIncomeLoss"],
    "total_assets": ["Assets"],
    "total_liabilities": ["Liabilities"],
    "total_equity": ["StockholdersEquity"],
    "cash_and_equivalents": ["CashAndCashEquivalentsAtCarryingValue"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "dividends_paid": ["PaymentsOfDividends"],
}


def _load_ticker_cik_map() -> dict[str, str]:
    """Cached locally since it's a ~10k-row file covering every US public ticker."""
    if TICKER_CIK_CACHE.exists():
        raw = json.loads(TICKER_CIK_CACHE.read_text(encoding="utf-8"))
    else:
        resp = requests.get(
            "https://www.sec.gov/files/company_tickers.json", headers=HEADERS, timeout=30
        )
        resp.raise_for_status()
        raw = resp.json()
        TICKER_CIK_CACHE.parent.mkdir(parents=True, exist_ok=True)
        TICKER_CIK_CACHE.write_text(json.dumps(raw), encoding="utf-8")
    return {
        entry["ticker"].upper(): str(entry["cik_str"]).zfill(10) for entry in raw.values()
    }


def get_cik_for_ticker(ticker: str) -> str | None:
    return _load_ticker_cik_map().get(ticker.upper())


def get_company_facts(cik: str) -> dict | None:
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    time.sleep(REQUEST_DELAY_SECONDS)
    resp = requests.get(url, headers=HEADERS, timeout=30)
    if resp.status_code == 404:
        return None  # not every company has full XBRL history
    resp.raise_for_status()
    return resp.json()


def _extract_by_period(facts: dict) -> dict:
    """Returns {period_type: {period_end_date: {our_col: value}}} from a companyfacts payload."""
    usgaap = facts.get("facts", {}).get("us-gaap", {})
    extracted: dict = {}

    for our_col, tags in EDGAR_TAG_MAP.items():
        for tag in tags:
            tag_data = usgaap.get(tag)
            if not tag_data:
                continue
            for unit_entries in tag_data.get("units", {}).values():
                for entry in unit_entries:
                    form = entry.get("form", "")
                    end = entry.get("end")
                    val = entry.get("val")
                    if end is None or val is None:
                        continue
                    if form == "10-K":
                        period_type = "FY"
                    elif form == "10-Q":
                        period_type = "Q"
                    else:
                        continue
                    period_bucket = extracted.setdefault(period_type, {}).setdefault(end, {})
                    period_bucket.setdefault(our_col, val)
            break  # found data for this column via this tag — don't also try the fallback tag
    return extracted


def supplement_fundamentals_from_edgar(conn, ticker: str, company_id: int) -> int:
    cik = get_cik_for_ticker(ticker)
    if not cik:
        return 0

    facts = get_company_facts(cik)
    if not facts:
        return 0

    extracted = _extract_by_period(facts)
    written = 0

    for period_type, periods in extracted.items():
        for period_end, edgar_vals in periods.items():
            existing = conn.execute(
                "SELECT * FROM fundamentals WHERE company_id = ? AND period_end_date = ? AND period_type = ?",
                (company_id, period_end, period_type),
            ).fetchone()

            if existing:
                fill = {k: v for k, v in edgar_vals.items() if existing[k] is None}
                if not fill:
                    continue
                new_source = "yfinance+edgar" if existing["source"] == "yfinance" else existing["source"]
                set_clause = ", ".join(f"{k} = ?" for k in fill)
                params = [*fill.values(), new_source, company_id, period_end, period_type]
                conn.execute(
                    f"UPDATE fundamentals SET {set_clause}, source = ?, updated_at = datetime('now') "
                    f"WHERE company_id = ? AND period_end_date = ? AND period_type = ?",
                    params,
                )
                written += 1
            else:
                fiscal_year = int(period_end[:4])
                fiscal_quarter = (int(period_end[5:7]) - 1) // 3 + 1 if period_type == "Q" else None
                columns = ", ".join(["company_id", "period_end_date", "period_type", "fiscal_year",
                                      "fiscal_quarter", "source", "raw_json", *edgar_vals.keys()])
                placeholders = ", ".join(["?"] * (7 + len(edgar_vals)))
                params = [
                    company_id, period_end, period_type, fiscal_year, fiscal_quarter, "edgar",
                    json.dumps(edgar_vals), *edgar_vals.values(),
                ]
                conn.execute(f"INSERT INTO fundamentals ({columns}) VALUES ({placeholders})", params)
                written += 1

    return written
