"""Database connection for the dashboard (same database as the CLI)."""
import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

from src import DEFAULT_DATABASE_URL


def connect():
    """Open a new connection; rows come back as dicts. Use as `with connect() as conn:`."""
    load_dotenv(os.path.join(os.getcwd(), ".env"))
    return psycopg.connect(os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL), row_factory=dict_row)
