"""The login screen. Staff and admins sign in with their university ID or
email and password; students get turned away."""
import psycopg
import streamlit as st

from src.dashboard import db, session
from src.constants import DASHBOARD_ROLES  # roles allowed to see analytics
from src.dashboard.constants import BAD_LOGIN, DB_UNAVAILABLE, STUDENT_REFUSED
from src.errors import AuthenticationError
from src.services import auth_service


# Shows the login form and, if the details check out, logs the user in.
def login_screen():
    # Once a student has tried, they just see this one line (as the spec says)
    if st.session_state.get("refused"):
        st.markdown(STUDENT_REFUSED)
        st.stop()

    st.title("BookMySpace Analytics")
    st.caption("Campus Learning Resources · staff and admin login")
    # A form means nothing is checked until the button is pressed
    with st.form("login"):
        login_id = st.text_input("University ID or email", key="login_id")
        password = st.text_input("Password", type="password", key="login_password")
        submitted = st.form_submit_button("Log in")
    if not submitted:
        return

    try:
        # The existing auth service does the lookup and checks the password
        # against the stored werkzeug hash
        user = auth_service.authenticate(db.get_connection(), login_id, password)
    except AuthenticationError:
        # Same message whether the account doesn't exist or the password is
        # wrong, so the form can't be used to find out who has an account
        st.error(BAD_LOGIN)
        return
    except psycopg.Error:
        db.reset_connection()
        st.error(DB_UNAVAILABLE)
        return

    # Correct details, but only staff/admin get in
    if user["role"] not in DASHBOARD_ROLES:
        st.session_state["refused"] = True
    else:
        session.log_in(user)
    st.rerun()   # redraw straight away as the logged-in (or refused) user
