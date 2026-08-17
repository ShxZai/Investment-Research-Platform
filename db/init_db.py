"""Creates the SQLite database from schema.sql if it doesn't already exist.
Safe to re-run: every statement in schema.sql is CREATE TABLE/INDEX IF NOT EXISTS."""

from pathlib import Path

from db.connection import get_connection, resolve_db_path

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def init_db() -> None:
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection() as conn:
        conn.executescript(schema_sql)
    print(f"Database ready at {resolve_db_path()}")


if __name__ == "__main__":
    init_db()
