"""Admin-only Approvals page: confirm or turn down pending bookings.

Students' equipment bookings start as pending and wait here for an admin.
Approving confirms the booking; rejecting cancels it and offers the slot to
the waiting list. Permissions come from src.services.auth_service
(`check_approve_booking`), so only admins can open this page.
"""
from datetime import datetime
from html import escape

import psycopg
import streamlit as st

from src.errors import PermissionDeniedError, ServiceError
from src.services import auth_service
from student_portal import actions, db, session
from student_portal.constants import DB_UNAVAILABLE, TYPE_LABELS
from student_portal.roles import get_role_pages
from student_portal.sidebar import sidebar

user = session.current_user()
pages = get_role_pages(user["role"])
sidebar(user, pages, current_title="Approvals")

st.title("Approvals")
st.caption("Admin only: confirm or turn down bookings waiting for approval, such as students' equipment bookings.")

try:
    auth_service.check_approve_booking(user)
except PermissionDeniedError as exc:
    st.error(str(exc))
    st.stop()

conn = db.get_connection()

feedback = st.session_state.pop("appr_feedback", None)
if feedback:
    st.success(feedback)

try:
    pending = actions.pending_approvals(conn, user)
except psycopg.Error:
    db.reset_connection()
    st.error(DB_UNAVAILABLE)
    st.stop()

now = datetime.now()
# Requests still to come first (soonest first), then ones whose time has passed (latest first)
coming = [b for b in pending if b["start_at"] >= now]
passed = sorted((b for b in pending if b["start_at"] < now), key=lambda b: b["start_at"], reverse=True)
pending = coming + passed
upcoming = len(coming)
st.html(
    '<div class="clr-cards">'
    f'<div class="clr-card"><div class="clr-card-label">Waiting for approval</div>'
    f'<div class="clr-card-value">{len(pending)}</div>'
    f'<div class="clr-note">{upcoming} still to come, {len(pending) - upcoming} already started or past</div></div>'
    "</div>"
)

if not pending:
    st.html('<div class="clr-empty">Nothing is waiting for approval.</div>')
    st.stop()


def _promoted_text(promoted):
    parts = [
        f"booking #{p['id']} for {p['user_name']} is now "
        + ("confirmed" if p["status"] == "confirmed" else "pending approval")
        for p in promoted
    ]
    return (" From the waiting list: " + "; ".join(parts) + ".") if parts else ""


rejecting_id = st.session_state.get("appr_rejecting_id")

for b in pending:
    bid = b["id"]
    type_label = TYPE_LABELS.get(b["resource_type"], b["resource_type"])
    date_str = f"{b['start_at']:%a %d %b %Y}"
    time_str = f"{b['start_at']:%H:%M}–{b['end_at']:%H:%M}"
    who = f"{b['user_name']} ({b['user_university_id']}" + (f" · {b['course_code']}" if b["course_code"] else "") + ")"
    past_note = " · <strong>this time has already started</strong>" if b["start_at"] < now else ""

    with st.container(border=True):
        st.html(
            '<div class="clr-booking-top">'
            f'<div><div class="clr-booking-title">{escape(b["resource_name"])}</div>'
            f'<div class="clr-booking-meta">'
            f'{escape(type_label)} · <strong>{escape(date_str)}</strong> · {escape(time_str)}{past_note}<br>'
            f'Requested by {escape(who)} · {b["attendees"]} attendee(s)<br>'
            f'Reason: {escape(b["reason"] or "No reason recorded")} · requested {b["created_at"]:%d %b %H:%M}'
            "</div></div>"
            '<div><span class="clr-badge clr-status-pending">Pending</span></div>'
            "</div>"
        )

        with st.container(horizontal=True):
            if st.button("Approve", key=f"appr_approve_{bid}", type="primary"):
                try:
                    actions.approve_user_booking(conn, user, bid)
                    st.session_state.pop("appr_rejecting_id", None)
                    st.session_state["appr_feedback"] = (
                        f"Approved booking #{bid}: {b['resource_name']} on {date_str} ({time_str}) "
                        f"for {b['user_name']} is confirmed."
                    )
                    st.rerun()
                except ServiceError as exc:
                    st.error(str(exc))
                except psycopg.Error:
                    db.reset_connection()
                    st.error(DB_UNAVAILABLE)
            if st.button("Reject", key=f"appr_reject_{bid}"):
                st.session_state["appr_rejecting_id"] = bid
                st.rerun()

        if rejecting_id == bid:
            st.markdown(
                f"Reject **{b['resource_name']}** on **{date_str} ({time_str})** for **{b['user_name']}**? "
                "The booking is cancelled and the slot goes to the waiting list."
            )
            with st.container(horizontal=True):
                if st.button("Confirm rejection", key=f"appr_confirm_reject_{bid}", type="primary"):
                    try:
                        result = actions.reject_user_booking(conn, user, bid)
                        st.session_state.pop("appr_rejecting_id", None)
                        st.session_state["appr_feedback"] = (
                            f"Rejected booking #{bid} for {b['user_name']}." + _promoted_text(result["promoted"])
                        )
                        st.rerun()
                    except ServiceError as exc:
                        st.error(str(exc))
                    except psycopg.Error:
                        db.reset_connection()
                        st.error(DB_UNAVAILABLE)
                if st.button("Keep pending", key=f"appr_keep_{bid}"):
                    st.session_state.pop("appr_rejecting_id", None)
                    st.rerun()
