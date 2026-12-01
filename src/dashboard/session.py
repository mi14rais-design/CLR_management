"""Keeps track of who is logged in.

Everything else asks current_user() rather than poking at st.session_state
directly, so if the way logins work ever changes, this is the only file to edit.
"""
import streamlit as st

SESSION_KEY = "user"


# The logged-in user as a dict (no password hash), or None if nobody is logged in.
def current_user():
    return st.session_state.get(SESSION_KEY)


# Stores the user for the rest of this browser session.
def log_in(user):
    st.session_state[SESSION_KEY] = user


# Logs out by clearing everything saved for this session (selected resource,
# dates and so on), apart from the database connection which can be reused.
def log_out():
    for key in list(st.session_state):
        if key != "db":
            del st.session_state[key]
