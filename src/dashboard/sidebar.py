"""The sidebar that appears on every dashboard page.

It shows the app name, who's logged in, links to the pages this role can see,
the date range, the CSV download and the log out button.
"""
import csv
import io
from datetime import date
from html import escape

import streamlit as st

from src.dashboard import analytics, db, session
from src.dashboard import format as fmt


# Draws the sidebar and returns (from date, to date, whether that's the default range).
# `pages` is the logged-in role's page list and `current_title` is the page we're on,
# so its link can be highlighted. `date_label` changes on the Resources page.
def sidebar(user, pages, current_title, date_label="Date range"):
    conn = db.get_connection()
    with st.sidebar:
        # App name, then a card with the user's initials, name, role and department
        card = analytics.user_card(conn, user["id"])
        st.html(
            '<div class="clr-app">BookMySpace Analytics</div><div class="clr-sub">Campus Learning Resources</div>'
            f'<div class="clr-user" style="margin-top:20px">'
            f'<div class="clr-avatar">{escape(fmt.initials(card["full_name"]))}</div>'
            f'<div><div class="clr-user-name">{escape(card["full_name"])}</div>'
            f'<div class="clr-user-role">{card["role"].title()} · {escape(card["department"])}</div></div></div>'
        )

        # One link per page. Each sits in its own keyed container so we can
        # target the current one with CSS and give it the white background.
        for i, page in enumerate(pages):
            with st.container(key=f"nav_{i}"):
                st.page_link(page)
        current = [p.title for p in pages].index(current_title)
        st.html(f"<style>.st-key-nav_{current} [data-testid=stPageLink-NavLink] {{ background:#fff; }}"
                f".st-key-nav_{current} [data-testid=stPageLink-NavLink] p {{ font-weight:600; }}</style>")
        st.divider()

        # Date range. The defaults are the first and last day with a booking
        # (or just today if the database is empty). Using widget keys means the
        # dates stick when you switch between pages.
        first, last = analytics.default_range(conn) or (date.today(), date.today())
        st.session_state.setdefault("date_from", first)
        st.session_state.setdefault("date_to", last)
        st.html('<div class="clr-period">Period</div>')
        st.markdown(date_label)
        left, right = st.columns(2, gap="small")
        d_from = left.date_input("from", key="date_from", format="DD/MM/YYYY", label_visibility="collapsed")
        d_to = right.date_input("to", key="date_to", format="DD/MM/YYYY", label_visibility="collapsed")
        st.divider()

        # CSV of every booking in the range (no names). It's disabled while the
        # dates are the wrong way round, since there's nothing sensible to export.
        rows = analytics.bookings_export(conn, d_from, d_to) if d_from <= d_to else []
        st.download_button("Download data (CSV)", to_csv(rows), file_name=f"clr_bookings_{d_from}_{d_to}.csv",
                           mime="text/csv", key="download", width="stretch", disabled=d_from > d_to)

        # Logging out wipes the session and reruns, which lands back on the login screen
        if st.button("Log out", key="logout", type="tertiary"):
            session.log_out()
            st.rerun()
    return d_from, d_to, (d_from, d_to) == (first, last)


# Turns the export rows into CSV text, header row first.
def to_csv(rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(analytics.EXPORT_COLUMNS)
    for r in rows:
        writer.writerow(r.values())
    return out.getvalue()
