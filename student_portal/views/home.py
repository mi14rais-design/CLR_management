"""Portal home page shown immediately after login, tailored to the user's role."""
from html import escape

import streamlit as st

from student_portal import db, queries, session
from student_portal.constants import ROLE_LABELS
from student_portal.roles import get_role_pages
from student_portal.sidebar import sidebar

ROLE_PERMISSIONS = {
    "student": (
        "Own bookings only",
        [
            "View, reschedule, or cancel only your own bookings (other students' records are private).",
            "Search available study rooms, computer labs, equipment, support sessions, and group spaces, "
            "or join the waiting list when a slot is taken.",
            "Equipment bookings need an admin's approval and show as Pending until then.",
            "Review your personal booking activity, hours booked, and cancellation history.",
        ],
    ),
    "staff": (
        "Staff account access",
        [
            "Manage your own resource bookings and check live availability across campus.",
            "Open the CLR Analytics dashboard from the sidebar for campus-wide reporting and CSV exports.",
            "Student-behalf booking management is restricted to admin accounts by backend access rules.",
        ],
    ),
    "admin": (
        "Admin tools enabled",
        [
            "Manage your own bookings and check resource availability across all departments.",
            "Admin tools: view user lists and manage bookings across student and staff accounts.",
            "Approve or reject pending bookings (such as students' equipment requests) on the Approvals page.",
            "Full access to both the CLR Portal and the CLR Analytics dashboard (link in the sidebar).",
        ],
    ),
}

user = session.current_user()
pages = get_role_pages(user["role"])
sidebar(user, pages, current_title="Portal home")

conn = db.get_connection()
card = queries.user_card(conn, user["id"])

role = user["role"]
role_label = ROLE_LABELS.get(role, role.title())
badge_class = f"clr-badge clr-badge-{role}" if role in ROLE_LABELS else "clr-badge"

st.title("Portal home")
st.caption(f"Signed in as {card['full_name']} ({card['university_id']})")

course_text = card["course_code"] or "Not course-linked"
if role == "student":
    status_text = "Enrolled" if card["enrolled"] else "Withdrawn / Inactive"
else:
    status_text = "Active account" if card["enrolled"] else "Inactive account"

st.html(
    '<div class="clr-cards">'
    f'<div class="clr-card"><div class="clr-card-label">Role</div>'
    f'<div class="clr-card-value"><span class="{badge_class}">{escape(role_label)}</span></div>'
    f'<div class="clr-note">{escape(status_text)}</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">University ID</div>'
    f'<div class="clr-card-value">{escape(card["university_id"])}</div>'
    f'<div class="clr-note">{escape(card["email"])}</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Department</div>'
    f'<div class="clr-card-value">{escape(card["department"])}</div>'
    f'<div class="clr-note">{escape(card["department_code"])}</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Course</div>'
    f'<div class="clr-card-value">{escape(course_text)}</div>'
    f'<div class="clr-note">{escape(card["course_name"] or "Staff / Admin account")}</div></div>'
    "</div>"
)

summary_title, bullets = ROLE_PERMISSIONS.get(role, ("Account access", []))
items_html = "".join(f"<li>{escape(b)}</li>" for b in bullets)
st.html(
    '<div class="clr-panel">'
    f'<div class="clr-panel-title">{escape(summary_title)}</div>'
    f'<ul class="clr-list">{items_html}</ul>'
    "</div>"
)
