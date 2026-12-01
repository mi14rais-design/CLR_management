"""Dashboard entry point:  streamlit run src/dashboard/app.py  (from the project root).

Log in first with the CLI:  python -m src.cli login <id>
"""
import psycopg
import streamlit as st

from src.dashboard import session
from src.dashboard.messages import DB_UNAVAILABLE, NO_DASHBOARD, NOT_LOGGED_IN
from src.dashboard.roles import ROLE_PAGES

st.set_page_config(page_title="CLR Dashboard", layout="wide")

try:
    user = session.current_user()
except psycopg.Error:  # show a short message, not a traceback with host/role details
    st.error(DB_UNAVAILABLE)
    st.stop()
if user is None:
    st.info(NOT_LOGGED_IN)
elif not ROLE_PAGES.get(user["role"]):
    st.info(NO_DASHBOARD.format(role=user["role"]))
else:
    st.sidebar.write(f"{user['full_name']} ({user['role']})")
    st.navigation(ROLE_PAGES[user["role"]]).run()
