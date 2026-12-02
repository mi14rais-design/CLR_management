"""Database connection helpers for the CLR Portal.

Uses DATABASE_URL from .env (falling back to src.DEFAULT_DATABASE_URL).
Unlike the read-only analytics dashboard, the portal opens a standard
read-write psycopg connection so booking actions can commit or roll back.
"""
import os

import psycopg
import streamlit as st
from dotenv import load_dotenv
from psycopg.rows import dict_row

from src import DEFAULT_DATABASE_URL


def connect():
    """Open a new PostgreSQL connection returning dict rows."""
    load_dotenv(os.path.join(os.getcwd(), ".env"))
    return psycopg.connect(
        os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        row_factory=dict_row,
    )


def get_connection():
    """Return this browser session's database connection, reconnecting if needed."""
    conn = st.session_state.get("db")
    if conn is None or conn.closed:
        conn = st.session_state["db"] = connect()
    elif conn.info.transaction_status == psycopg.pq.TransactionStatus.INERROR:
        conn.rollback()
    return conn


def commit(conn):
    """Commit the current transaction on `conn`."""
    conn.commit()


def rollback(conn):
    """Roll back the current transaction on `conn`."""
    conn.rollback()


def reset_connection():
    """Close and discard a broken session connection so the next call starts fresh."""
    conn = st.session_state.pop("db", None)
    if conn is not None and not conn.closed:
        conn.close()
