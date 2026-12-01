"""Database connection for the dashboard (same database as the CLI, read only)."""
import os

import psycopg
import streamlit as st
from dotenv import load_dotenv
from psycopg.rows import dict_row

from src import DEFAULT_DATABASE_URL


# Open a new read-only connection; rows come back as dicts.
def connect():
    load_dotenv(os.path.join(os.getcwd(), ".env"))   # DATABASE_URL lives in .env
    conn = psycopg.connect(
        os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL), row_factory=dict_row, autocommit=True
    )
    # Every statement on this connection is read only: the dashboard never writes
    conn.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
    return conn


# The connection for this browser session, opened once and reused on every rerun.
def get_connection():
    conn = st.session_state.get("db")
    if conn is None or conn.closed:
        conn = st.session_state["db"] = connect()
    return conn


# Drop a broken connection so the next rerun opens a fresh one.
def reset_connection():
    conn = st.session_state.pop("db", None)
    if conn is not None:
        conn.close()
