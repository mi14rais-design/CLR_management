"""Session state helpers for the currently logged-in user."""
import streamlit as st

SESSION_KEY = "user"


def current_user():
    """Return the logged-in user dict (without password_hash), or None."""
    return st.session_state.get(SESSION_KEY)


def log_in(user):
    """Store the authenticated user dict in the browser session."""
    st.session_state[SESSION_KEY] = user


def log_out():
    """Clear session state on logout while keeping the reusable DB connection."""
    for key in list(st.session_state):
        if key != "db":
            del st.session_state[key]
