"""The login screen: university ID or email plus password, staff and admins only."""
import psycopg
import streamlit as st

from src.dashboard import db, session
from src.dashboard.constants import BAD_LOGIN, DB_UNAVAILABLE, STUDENT_REFUSED
from src.errors import AuthenticationError
from src.services import auth_service

DASHBOARD_ROLES = ("staff", "admin")


# Draw the login form and log the user in when the details are right.
def login_screen():
    # A refused student sees one line and nothing else
    if st.session_state.get("refused"):
        st.markdown(STUDENT_REFUSED)
        st.stop()

    st.title("CLR Analytics")
    st.caption("Campus Learning Resources · staff and admin login")
    with st.form("login"):
        login_id = st.text_input("University ID or email", key="login_id")
        password = st.text_input("Password", type="password", key="login_password")
        submitted = st.form_submit_button("Log in")
    if not submitted:
        return

    try:
        # werkzeug's check_password_hash runs inside authenticate()
        user = auth_service.authenticate(db.get_connection(), login_id, password)
    except AuthenticationError:
        st.error(BAD_LOGIN)              # same message for unknown user and wrong password
        return
    except psycopg.Error:
        db.reset_connection()
        st.error(DB_UNAVAILABLE)
        return

    if user["role"] not in DASHBOARD_ROLES:
        st.session_state["refused"] = True
    else:
        session.log_in(user)
    st.rerun()
