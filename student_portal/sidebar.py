"""Shared sidebar for BookMySpace, matching the analytics dashboard's layout and styling.

Staff and admins also get a link to the separate BookMySpace analytics dashboard
(ANALYTICS_URL in .env), which opens in a new tab with its own login.
"""
from html import escape

import streamlit as st

from src import config
from src.constants import DASHBOARD_ROLES
from student_portal import db, queries, session
from student_portal.constants import ROLE_LABELS


def sidebar(user, pages, current_title):
    """Render the sidebar with brand, user card, role navigation, and log out button."""
    conn = db.get_connection()
    card = queries.user_card(conn, user["id"])
    full_name = card["full_name"] if card else user["full_name"]
    department = card["department"] if card else ""
    role_label = ROLE_LABELS.get(user["role"], user["role"].title())

    with st.sidebar:
        st.html(
            '<div class="clr-app">BookMySpace</div>'
            '<div class="clr-sub">Campus Learning Resources</div>'
            '<div class="clr-user" style="margin-top:20px">'
            f'<div class="clr-avatar">{escape(queries.initials(full_name))}</div>'
            f'<div><div class="clr-user-name">{escape(full_name)}</div>'
            f'<div class="clr-user-role">{escape(role_label)}'
            + (f" · {escape(department)}" if department else "")
            + "</div></div></div>"
        )

        for i, page in enumerate(pages):
            with st.container(key=f"nav_{i}"):
                st.page_link(page)

        titles = [p.title for p in pages]
        if current_title in titles:
            current_idx = titles.index(current_title)
            st.html(
                f"<style>"
                f".st-key-nav_{current_idx} [data-testid=stPageLink-NavLink] {{ background:#fff; }}"
                f".st-key-nav_{current_idx} [data-testid=stPageLink-NavLink] p {{ font-weight:600; }}"
                f"</style>"
            )

        if user["role"] in DASHBOARD_ROLES:
            with st.container(key="nav_analytics"):
                st.page_link(
                    config.analytics_url(),
                    label="Analytics dashboard",
                    icon=":material/open_in_new:",
                    help="Opens the BookMySpace analytics dashboard in a new tab. Log in there with the same university ID and password.",
                )

        st.divider()

        if st.button("Log out", key="logout", type="secondary", width="stretch"):
            session.log_out()
            st.rerun()
