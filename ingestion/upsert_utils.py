"""Idempotent upsert helpers shared by every ingestion module, plus the
ticker -> company_id resolver they all depend on."""

import sqlite3


def upsert(conn: sqlite3.Connection, table: str, unique_cols: list[str], row: dict) -> None:
    """INSERT ... ON CONFLICT(unique_cols) DO UPDATE — re-running ingestion
    refreshes existing rows in place instead of duplicating them."""
    columns = list(row.keys())
    placeholders = ", ".join(f":{c}" for c in columns)
    col_list = ", ".join(columns)
    update_cols = [c for c in columns if c not in unique_cols]

    sql = (
        f"INSERT INTO {table} ({col_list}) VALUES ({placeholders}) "
        f"ON CONFLICT({', '.join(unique_cols)}) "
    )
    if update_cols:
        update_clause = ", ".join(f"{c}=excluded.{c}" for c in update_cols)
        sql += f"DO UPDATE SET {update_clause}"
    else:
        sql += "DO NOTHING"

    conn.execute(sql, row)


def insert_or_ignore(conn: sqlite3.Connection, table: str, row: dict) -> None:
    """For immutable rows (e.g. news_articles) — duplicates are skipped, never updated."""
    columns = list(row.keys())
    placeholders = ", ".join(f":{c}" for c in columns)
    col_list = ", ".join(columns)
    sql = f"INSERT OR IGNORE INTO {table} ({col_list}) VALUES ({placeholders})"
    conn.execute(sql, row)


def get_or_create_company(
    conn: sqlite3.Connection,
    ticker: str,
    sector: str | None = None,
    industry: str | None = None,
    name: str | None = None,
) -> int:
    """Resolve a ticker to its companies.id, inserting a placeholder row if this
    is the first time we've seen it. name/sector/industry are refreshed if a
    non-null value is supplied (e.g. once yfinance's .info has loaded a real name)."""
    row = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()
    if row is None:
        conn.execute(
            """INSERT INTO companies (ticker, name, sector, industry)
               VALUES (?, ?, ?, ?)""",
            (ticker, name or ticker, sector, industry),
        )
        row = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()
    elif name or sector or industry:
        updates, params = [], []
        for col, val in (("name", name), ("sector", sector), ("industry", industry)):
            if val:
                updates.append(f"{col} = ?")
                params.append(val)
        if updates:
            updates.append("updated_at = datetime('now')")
            params.append(ticker)
            conn.execute(f"UPDATE companies SET {', '.join(updates)} WHERE ticker = ?", params)
    return row["id"]
