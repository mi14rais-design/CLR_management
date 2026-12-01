"""Admin dashboard pages. Paths are relative to src/dashboard/app.py.

To add a page later (e.g. booking editing): create roles/admin_pages/bookings.py
and add  st.Page("roles/admin_pages/bookings.py", title="Manage bookings", icon=":material/edit_calendar:")
"""
import streamlit as st

PAGES = [
    st.Page("roles/admin_pages/overview.py", title="Dashboard", icon=":material/dashboard:", default=True),
]
