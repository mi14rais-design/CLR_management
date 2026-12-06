"""Entry point for the BookMySpace analytics dashboard.

Run it from the project root with:  streamlit run src/dashboard/app.py

Streamlit re-runs this whole file every time someone clicks something, so it
just checks who's logged in and then either shows the login screen or hands
over to whichever page they're on.
"""
import psycopg
import streamlit as st

from src.dashboard import db, session
from src.dashboard.charts import GLOBAL_CSS
from src.dashboard.constants import DB_UNAVAILABLE
from src.dashboard.login import login_screen
from src.dashboard.roles import ROLE_PAGES

st.set_page_config(page_title="BookMySpace Analytics", layout="wide")
st.html(GLOBAL_CSS)   # shared styling for every page

user = session.current_user()
if user is None:
    # Nobody logged in yet
    login_screen()
else:
    # Each role has its own list of pages. The built-in menu is hidden because
    # the sidebar draws its own links to match the design.
    page = st.navigation(ROLE_PAGES.get(user["role"], []), position="hidden")
    try:
        page.run()
    except psycopg.Error:
        # If the database drops out mid-way, show a short message rather than a
        # traceback, and throw the connection away so the next click reconnects
        db.reset_connection()
        st.error(DB_UNAVAILABLE)
