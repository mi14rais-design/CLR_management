"""Entry point for the CLR Student & Staff Portal.

Run from the CLR_management folder:
    streamlit run student_portal/app.py
"""
import sys
from pathlib import Path

# Ensure the project root is importable when launched directly via `streamlit run`
_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import psycopg  # noqa: E402
import streamlit as st  # noqa: E402

from student_portal import db, session  # noqa: E402
from student_portal.constants import DB_UNAVAILABLE, UNKNOWN_ROLE  # noqa: E402
from student_portal.login import login_screen  # noqa: E402
from student_portal.roles import get_role_pages  # noqa: E402
from student_portal.styles import GLOBAL_CSS  # noqa: E402

st.set_page_config(page_title="BookMySpace", layout="wide")
st.html(GLOBAL_CSS)

user = session.current_user()
if user is None:
    login_screen()
else:
    pages = get_role_pages(user.get("role"))
    if not pages:
        st.error(UNKNOWN_ROLE)
        if st.button("Log out", key="logout_unknown"):
            session.log_out()
            st.rerun()
    else:
        page = st.navigation(pages, position="hidden")
        try:
            page.run()
        except psycopg.Error:
            db.reset_connection()
            st.error(DB_UNAVAILABLE)
