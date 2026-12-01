"""Database connection handling (data access layer) for PostgreSQL.

One connection is opened per request, stored on Flask's `g` object, and
closed when the request ends. Rows come back as dicts: row["status"].

Note: psycopg uses %s as the placeholder (not ?), and you get a new row's id
with "INSERT ... RETURNING id".
"""
from pathlib import Path

import click
import psycopg
from flask import current_app, g
from flask.cli import with_appcontext
from psycopg.rows import dict_row

SCHEMA_FILE = Path(__file__).with_name("schema.sql")
SEED_FILE = Path(__file__).with_name("seed.sql")


def get_db():
    """Return the connection for the current request, opening it if needed."""
    if "db" not in g:
        g.db = psycopg.connect(current_app.config["DATABASE_URL"], row_factory=dict_row)
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()  # anything not committed is rolled back


def run_sql_file(conn, path):
    """Run every statement in a .sql file on `conn` (does not commit).

    No parameters are passed, so psycopg sends the whole file as one script.
    """
    conn.execute(Path(path).read_text(encoding="utf-8"))


def init_db():
    """Drop and recreate every table, type and trigger from schema.sql."""
    conn = get_db()
    run_sql_file(conn, SCHEMA_FILE)
    conn.commit()


def seed_db():
    """Replace all data with the sample data in seed.sql."""
    conn = get_db()
    run_sql_file(conn, SEED_FILE)
    conn.commit()


@click.command("init-db")
@click.option("--seed", is_flag=True, help="Also load the sample data from seed.sql.")
@with_appcontext
def init_db_command(seed):
    """Clear existing data and create new tables."""
    init_db()
    click.echo("Initialised the database.")
    if seed:
        seed_db()
        click.echo("Loaded sample data.")


@click.command("seed-db")
@with_appcontext
def seed_db_command():
    """Replace all data with the sample data (tables must already exist)."""
    seed_db()
    click.echo("Loaded sample data.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(seed_db_command)
