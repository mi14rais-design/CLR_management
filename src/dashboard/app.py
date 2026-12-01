"""CLR Analytics dashboard.  Run from the project root:  streamlit run src/dashboard/app.py

Staff and admins log in with their university ID or email; students are refused.
"""
import psycopg
import streamlit as st

from src.dashboard import db, session
from src.dashboard.charts import GLOBAL_CSS
from src.dashboard.constants import DB_UNAVAILABLE
from src.dashboard.login import login_screen
from src.dashboard.roles import ROLE_PAGES

st.set_page_config(page_title="CLR Analytics", layout="wide")
st.html(GLOBAL_CSS)

user = session.current_user()
if user is None:
    login_screen()
else:
    # Each role has its own page list; the sidebar draws the links itself
    page = st.navigation(ROLE_PAGES.get(user["role"], []), position="hidden")
    try:
        page.run()
    except psycopg.Error:
        # Lost the database: show a short message, never a traceback
        db.reset_connection()
        st.error(DB_UNAVAILABLE)
