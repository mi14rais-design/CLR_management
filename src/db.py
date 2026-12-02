"""Database setup: build the tables and load the demo data.

Run from the project folder through the CLI:

    python -m src.cli init-db --seed --yes   (drop and rebuild every table, then load the demo data)
    python -m src.cli seed-db --yes          (replace all data with the demo data)

The tests use these functions too. Each one takes an open psycopg connection
and never commits: the caller commits or rolls back.

Note: psycopg uses %s as the placeholder (not ?), and you get a new row's id
with "INSERT ... RETURNING id".
"""
from pathlib import Path

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
SEED_FILE = Path(__file__).with_name("seed.sql")


def run_sql_file(conn, path):
    """Run every statement in a .sql file on `conn` (does not commit).

    No parameters are passed, so psycopg sends the whole file as one script.
    """
    conn.execute(Path(path).read_text(encoding="utf-8"))


def init_db(conn):
    """Drop and recreate every table, type and trigger from schema.sql (deletes all data)."""
    run_sql_file(conn, SCHEMA_FILE)


def seed_db(conn):
    """Replace all data with the sample data in seed.sql (the tables must exist)."""
    run_sql_file(conn, SEED_FILE)
