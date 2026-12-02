"""Login screen for the CLR Portal.

Reuses src.services.auth_service.authenticate() so university ID/email lookup
and Werkzeug scrypt password verification stay identical across CLI, analytics
dashboard, and student portal.
"""
import psycopg
import streamlit as st

from src.errors import AuthenticationError
from src.services import auth_service
from student_portal import db, session
from student_portal.constants import BAD_LOGIN, DB_UNAVAILABLE, EMPTY_LOGIN
from student_portal.styles import LOGIN_PAGE_CSS


def login_screen():
    """Render the sign-in form and authenticate the user into session state."""
    st.html(LOGIN_PAGE_CSS)
    st.html(
        '<div class="clr-login-head">'
        '<div class="clr-login-title">CLR Portal</div>'
        '<div class="clr-login-sub">'
        "Campus Learning Resources · Sign in with your university ID or email and password."
        "</div></div>"
    )

    with st.form("login"):
        login_id = st.text_input("University ID or email", key="login_id")
        password = st.text_input("Password", type="password", key="login_password")
        submitted = st.form_submit_button("Log in", type="primary")

    if not submitted:
        return

    if not (login_id or "").strip() or not (password or ""):
        st.error(EMPTY_LOGIN)
        return

    try:
        user = auth_service.authenticate(db.get_connection(), login_id, password)
    except AuthenticationError:
        st.error(BAD_LOGIN)
        return
    except psycopg.Error:
        db.reset_connection()
        st.error(DB_UNAVAILABLE)
        return

    session.log_in(user)
    st.rerun()
