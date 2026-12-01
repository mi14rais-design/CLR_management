"""Who is logged in to the dashboard.

current_user() is the one place the dashboard learns the user. The login
screen (login.py) stores the user here after checking the password.
"""
import streamlit as st

SESSION_KEY = "user"


# The logged-in user (no password hash), or None when nobody is logged in.
def current_user():
    return st.session_state.get(SESSION_KEY)


# Remember the user for the rest of this browser session.
def log_in(user):
    st.session_state[SESSION_KEY] = user


# Forget the user and everything chosen on the pages.
def log_out():
    for key in list(st.session_state):
        if key != "db":                      # keep the open connection
            del st.session_state[key]
