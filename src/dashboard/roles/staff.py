"""Staff dashboard pages. Paths are relative to src/dashboard/app.py.

Same analytics pages as admin; add staff-only pages to this list.
"""
import streamlit as st

PAGES = [
    st.Page("views/overview.py", title="Overview", default=True),
    st.Page("views/resources.py", title="Resources"),
]
