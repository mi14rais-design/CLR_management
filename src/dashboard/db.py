"""Database connection for the dashboard. It's the same database the CLI
uses, but the dashboard only ever reads from it."""
import os

import psycopg
import streamlit as st
from dotenv import load_dotenv
from psycopg.rows import dict_row

from src import DEFAULT_DATABASE_URL


# Opens a new connection. Rows come back as dicts so we can write row["name"].
def connect():
    # DATABASE_URL is kept in the .env file, same as for the rest of the app
    load_dotenv(os.path.join(os.getcwd(), ".env"))
    conn = psycopg.connect(
        os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL), row_factory=dict_row, autocommit=True
    )
    # Make the whole session read-only, so even a mistake in a query can't change data
    conn.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
    return conn


# Gets this browser session's connection. It's opened the first time and then
# kept in session_state, so we're not reconnecting on every click.
def get_connection():
    conn = st.session_state.get("db")
    if conn is None or conn.closed:
        conn = st.session_state["db"] = connect()
    return conn


# Closes and forgets a connection that has gone wrong, so the next call to
# get_connection() starts fresh.
def reset_connection():
    conn = st.session_state.pop("db", None)
    if conn is not None:
        conn.close()
