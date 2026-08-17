"""Shared SQLite connection helper. Every module (ingestion, analysis, scoring,
dashboard) goes through get_connection() so they all point at the same DB file."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "db" / "investment_research.db"


def resolve_db_path() -> Path:
    override = os.environ.get("DB_PATH")
    if override:
        path = Path(override)
        return path if path.is_absolute() else PROJECT_ROOT / path
    return DEFAULT_DB_PATH


@contextmanager
def get_connection():
    db_path = resolve_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
