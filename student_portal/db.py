"""Database connection helpers for the CLR Portal.

Uses DATABASE_URL from .env (see src/config.py).
Connections open with autocommit=True so read queries never leave idle
transactions holding table locks; write operations wrap work in `transaction()`.
"""
from contextlib import contextmanager

import psycopg
import streamlit as st
from psycopg.rows import dict_row

from src import config


def connect():
    """Open a new PostgreSQL connection returning dict rows (autocommit for reads)."""
    return psycopg.connect(config.database_url(), row_factory=dict_row, autocommit=True)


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
