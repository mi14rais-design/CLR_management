"""Database connection helpers for the CLR Portal.

Uses DATABASE_URL from .env (falling back to src.DEFAULT_DATABASE_URL).
Connections open with autocommit=True so read queries never leave idle
transactions holding table locks; write operations wrap work in `transaction()`.
"""
from contextlib import contextmanager
import os

import psycopg
import streamlit as st
from dotenv import load_dotenv
from psycopg.rows import dict_row

from src import DEFAULT_DATABASE_URL


def connect():
    """Open a new PostgreSQL connection returning dict rows (autocommit for reads)."""
    load_dotenv(os.path.join(os.getcwd(), ".env"))
    return psycopg.connect(
        os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        row_factory=dict_row,
        autocommit=True,
    )


def get_connection():
    """Return this browser session's database connection, reconnecting if needed."""
    conn = st.session_state.get("db")
    if conn is None or conn.closed:
        conn = st.session_state["db"] = connect()
    elif conn.info.transaction_status == psycopg.pq.TransactionStatus.INERROR:
        conn.rollback()
    return conn


@contextmanager
def transaction(conn):
    """Run a write block in an explicit transaction (or nested savepoint in tests)."""
    with conn.transaction():
        yield


def commit(conn):
    """Commit if the connection is not in autocommit mode."""
    if not conn.autocommit:
        conn.commit()


def rollback(conn):
    """Roll back if the connection is not in autocommit mode."""
    if not conn.autocommit:
        conn.rollback()


def reset_connection():
    """Close and discard a broken session connection so the next call starts fresh."""
    conn = st.session_state.pop("db", None)
    if conn is not None and not conn.closed:
        conn.close()
