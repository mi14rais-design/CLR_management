"""My Activity page: personal bookings, hours booked, cancellations, and charts.

All metrics are strictly scoped to the logged-in user's session ID.
"""
from html import escape

import psycopg
import streamlit as st

from student_portal import db, queries, session
from student_portal.constants import BLUE, DB_UNAVAILABLE, MUTED, ORANGE, TYPE_LABELS
from student_portal.roles import get_role_pages
from student_portal.sidebar import sidebar

user = session.current_user()
pages = get_role_pages(user["role"])
sidebar(user, pages, current_title="My activity")

st.title("My activity")
st.caption("Your personal bookings, hours booked, and cancellations across term.")

conn = db.get_connection()

try:
    summary = queries.student_activity_summary(conn, user["id"])
    by_resource = queries.student_activity_by_resource(conn, user["id"])
    weekly = queries.student_activity_weekly(conn, user["id"])
except psycopg.Error:
    db.reset_connection()
    st.error(DB_UNAVAILABLE)
    st.stop()

cancel_rate = (summary["cancelled"] / summary["total_made"] * 100) if summary["total_made"] else 0.0

st.html(
    '<div class="clr-cards">'
    f'<div class="clr-card"><div class="clr-card-label">Bookings</div>'
    f'<div class="clr-card-value">{summary["active_bookings"]}</div>'
    f'<div class="clr-note">{summary["total_made"]} made, {summary["cancelled"]} cancelled</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Hours booked</div>'
    f'<div class="clr-card-value">{summary["hours_booked"]:.1f}</div>'
    f'<div class="clr-note">Cancelled bookings excluded</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Cancellations</div>'
    f'<div class="clr-card-value">{summary["cancelled"]}</div>'
    f'<div class="clr-note">{cancel_rate:.1f}% · {summary["late_cancelled"]} within 24h of start</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Upcoming / Completed</div>'
    f'<div class="clr-card-value">{summary["upcoming"]} / {summary["completed"]}</div>'
    f'<div class="clr-note">{summary["no_shows"]} no-show(s)</div></div>'
    "</div>"
)

if summary["total_made"] == 0:
    st.html(
        '<div class="clr-empty">No bookings recorded yet. Use <strong>Find availability</strong> to book a room, lab, or equipment.</div>'
    )
    st.stop()


def _bar_rows(items, scale, colour):
    if not items:
        return '<div class="clr-empty">No active bookings to display.</div>'
    peak = max(scale, 1)
    rows_html = []
    for label, count, right_text in items:
        pct = min(100, round(count / peak * 100))
        rows_html.append(
            '<div class="clr-bar-row">'
            f'<div class="clr-bar-label" title="{escape(label)}">{escape(label)}</div>'
            f'<div class="clr-track"><div class="clr-fill" style="width:{pct}%;background:{colour}"></div></div>'
            f'<div class="clr-num">{escape(right_text)}</div>'
            "</div>"
        )
    return f'<div class="clr-bars">{"".join(rows_html)}</div>'


# ---- Panel 1 & 2: Bookings by resource | Status breakdown ----
res_items = [
    (
        r["resource_name"],
        r["bookings"],
        f"{r['bookings']} ({r['hours']:.1f}h)",
    )
    for r in by_resource[:8]
]
res_scale = max((r["bookings"] for r in by_resource), default=1)

status_items = [
    ("Upcoming / Open", summary["upcoming"], str(summary["upcoming"])),
    ("Completed", summary["completed"], str(summary["completed"])),
    ("Cancelled", summary["cancelled"], str(summary["cancelled"])),
    ("No-show", summary["no_shows"], str(summary["no_shows"])),
]
status_scale = max((c for _, c, _ in status_items), default=1)

status_bars = []
status_colours = {
    "Upcoming / Open": BLUE,
    "Completed": "#1b64be",
    "Cancelled": MUTED,
    "No-show": ORANGE,
}
for label, count, right_text in status_items:
    pct = min(100, round(count / max(status_scale, 1) * 100))
    status_bars.append(
        '<div class="clr-bar-row">'
        f'<div class="clr-bar-label">{escape(label)}</div>'
        f'<div class="clr-track"><div class="clr-fill" style="width:{pct}%;background:{status_colours[label]}"></div></div>'
        f'<div class="clr-num">{escape(right_text)}</div>'
        "</div>"
    )

st.html(
    '<div class="clr-grid2">'
    '<div class="clr-panel"><div class="clr-panel-title">Bookings by resource</div>'
    + _bar_rows(res_items, res_scale, BLUE)
    + "</div>"
    '<div class="clr-panel"><div class="clr-panel-title">Status & cancellation breakdown</div>'
    + f'<div class="clr-bars">{"".join(status_bars)}</div>'
    + '<div class="clr-note">Cancellations within 24 hours of start are counted as late cancellations.</div>'
    + "</div></div>"
)

# ---- Panel 3: Weekly bookings over time ----
if weekly:
    w_peak = max(max(w["bookings"], w["cancelled"]) for w in weekly) or 1
    cols_html = []
    for w in weekly:
        b_h = round(w["bookings"] / w_peak * 86) if w["bookings"] else 0
        c_h = round(w["cancelled"] / w_peak * 86) if w["cancelled"] else 0
        lbl = f"{w['week_start'].day} {w['week_start']:%b}"
        cols_html.append(
            '<div class="clr-wbar">'
            '<div class="clr-wbar-pair">'
            f'<div style="display:flex;flex-direction:column;align-items:center">'
            f'<div class="clr-wbar-n">{w["bookings"]}</div>'
            f'<div class="clr-wbar-b" style="height:{max(b_h, 2 if w["bookings"] else 0)}px;background:{BLUE}"></div></div>'
            f'<div style="display:flex;flex-direction:column;align-items:center">'
            f'<div class="clr-wbar-n" style="color:{ORANGE}">{w["cancelled"]}</div>'
            f'<div class="clr-wbar-b" style="height:{max(c_h, 2 if w["cancelled"] else 0)}px;background:{ORANGE}"></div></div>'
            "</div>"
            f'<div class="clr-wbar-lbl">{escape(lbl)}</div>'
            "</div>"
        )

    st.html(
        '<div class="clr-panel">'
        '<div class="clr-panel-title">Weekly bookings</div>'
        '<div class="clr-legend">'
        f'<span><span class="clr-swatch" style="background:{BLUE}"></span>Booked (active)</span>'
        f'<span><span class="clr-swatch" style="background:{ORANGE}"></span>Cancelled</span>'
        "</div>"
        f'<div class="clr-wbars">{"".join(cols_html)}</div>'
        "</div>"
    )
