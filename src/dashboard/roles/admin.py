"""Admin dashboard pages. Paths are relative to src/dashboard/app.py.

The first page listed opens after login. Admin and staff share the analytics
pages, but each role has its own list, so admin-only pages go here.
To add one: create views/<name>.py and add st.Page("views/<name>.py", title="...").
"""
import streamlit as st

PAGES = [
    st.Page("views/overview.py", title="Overview", default=True),
    st.Page("views/resources.py", title="Resources"),
]
