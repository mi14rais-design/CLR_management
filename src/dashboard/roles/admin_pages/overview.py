"""Admin main dashboard. Empty on purpose: analytics and insights go in the sections below."""
import streamlit as st

from src.dashboard import session

user = session.current_user()

st.title("Admin dashboard")
st.caption(f"Welcome, {user['full_name']}")

for column, heading in zip(st.columns(3), ("Bookings", "Resource utilisation", "Insights")):
    with column.container(border=True):
        st.subheader(heading)
        st.info("Analytics coming soon")
