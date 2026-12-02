"""Student portal pages. Paths are relative to student_portal/app.py."""
import streamlit as st

PAGES = [
    st.Page("views/home.py", title="Portal home", default=True),
]
