"""My Bookings page: view, filter, reschedule/edit, and cancel your own bookings.

All queries and mutations are strictly scoped to the logged-in user's session ID.
"""
from datetime import datetime
from html import escape

import psycopg
import streamlit as st

from src.errors import BookingClashError, NotFoundError, PermissionDeniedError, ServiceError
from student_portal import actions, db, queries, session
from student_portal.constants import (
    BOOKING_STATUSES,
    DB_UNAVAILABLE,
    EDIT_RULE_NOTE,
    CANCELLABLE_STATUSES,
    OPEN_STATUSES,
    WAITLISTED,
    RESOURCE_TYPES,
    STATUS_LABELS,
    status_note,
    status_text,
    TYPE_LABELS,
)
from student_portal.roles import get_role_pages
from student_portal.sidebar import sidebar

user = session.current_user()
pages = get_role_pages(user["role"])
sidebar(user, pages, current_title="My bookings")

st.title("My bookings")
st.caption("View, filter, reschedule, or cancel your own bookings.")

conn = db.get_connection()

# ---- 1. Filters ----
with st.container(border=True):
    c1, c2, c3 = st.columns([1.2, 1, 1])
    search_text = c1.text_input(
        "Search bookings",
        help="Filter by resource name, location, or reason.",
        key="mb_search",
    )
    status_options = ["all", *BOOKING_STATUSES]
    status_choice = c2.selectbox(
        "Status",
        status_options,
        format_func=lambda s: "All statuses" if s == "all" else STATUS_LABELS.get(s, s),
        key="mb_status",
    )
    type_options = ["all", *RESOURCE_TYPES]
    type_choice = c3.selectbox(
        "Resource type",
        type_options,
        format_func=lambda t: "All types" if t == "all" else TYPE_LABELS.get(t, t),
        key="mb_type",
    )

    d1, d2, d3 = st.columns([1, 1, 0.8], vertical_alignment="bottom")
    date_from = d1.date_input("From date (optional)", value=None, format="DD/MM/YYYY", key="mb_from")
    date_to = d2.date_input("To date (optional)", value=None, format="DD/MM/YYYY", key="mb_to")
    if d3.button("Reset filters", key="mb_reset", width="stretch"):
        for k in ("mb_search", "mb_status", "mb_type", "mb_from", "mb_to"):
            st.session_state.pop(k, None)
        st.rerun()

if date_from and date_to and date_from > date_to:
    st.error("The 'From date' must be on or before the 'To date'.")
    st.stop()

try:
    rows = queries.student_bookings(
        conn,
        user["id"],
        resource_type=None if type_choice == "all" else type_choice,
        status=None if status_choice == "all" else status_choice,
        date_from=date_from,
        date_to=date_to,
        search=search_text,
    )
except psycopg.Error:
    db.reset_connection()
    st.error(DB_UNAVAILABLE)
    st.stop()

# ---- 2. Summary cards ----
open_count = sum(1 for r in rows if r["status"] in OPEN_STATUSES)
completed_count = sum(1 for r in rows if r["status"] == "completed")
cancelled_count = sum(1 for r in rows if r["status"] == "cancelled")

st.html(
    '<div class="clr-cards">'
    f'<div class="clr-card"><div class="clr-card-label">Matching bookings</div>'
    f'<div class="clr-card-value">{len(rows)}</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Upcoming / open</div>'
    f'<div class="clr-card-value">{open_count}</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Completed</div>'
    f'<div class="clr-card-value">{completed_count}</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Cancelled</div>'
    f'<div class="clr-card-value">{cancelled_count}</div></div>'
    "</div>"
)

# ---- 3. Feedback banner from last action ----
feedback = st.session_state.pop("mb_feedback", None)
if feedback:
    st.success(feedback)

# ---- 4. Bookings list ----
if not rows:
    st.html('<div class="clr-empty">No bookings match your current filters.</div>')
    st.stop()

editing_id = st.session_state.get("mb_editing_id")
cancelling_id = st.session_state.get("mb_cancelling_id")

for b in rows:
    bid = b["id"]
    status = b["status"]
    status_label = status_text(b)
    note = status_note(b)
    note_html = f'<br><em>{escape(note)}</em>' if note else ''
    type_label = TYPE_LABELS.get(b["resource_type"], b["resource_type"])
    date_str = f"{b['start_at']:%a %d %b %Y}"
    time_str = f"{b['start_at']:%H:%M}–{b['end_at']:%H:%M}"
    location_str = b["resource_location"] or "Campus"
    reason_str = b["reason"] or "No reason recorded"

    with st.container(border=True):
        st.html(
            '<div class="clr-booking-top">'
            f'<div><div class="clr-booking-title">{escape(b["resource_name"])}</div>'
            f'<div class="clr-booking-meta">'
            f'{escape(type_label)} · {escape(location_str)} · {escape(b["department_code"])}<br>'
            f'<strong>{escape(date_str)}</strong> · {escape(time_str)} · '
            f'{b["attendees"]} / {b["resource_capacity"]} attendees<br>'
            f'Reason: {escape(reason_str)}{note_html}'
            f"</div></div>"
            f'<div><span class="clr-badge clr-status-{escape(status)}">{escape(status_label)}</span></div>'
            "</div>"
        )

        if status in CANCELLABLE_STATUSES:
            with st.container(horizontal=True):
                if status in OPEN_STATUSES and st.button("Edit / Reschedule", key=f"edit_btn_{bid}"):
                    st.session_state["mb_editing_id"] = bid
                    st.session_state.pop("mb_cancelling_id", None)
                    st.rerun()
                cancel_text = "Leave waiting list" if status == WAITLISTED else "Cancel booking"
                if st.button(cancel_text, key=f"cancel_btn_{bid}"):
                    st.session_state["mb_cancelling_id"] = bid
                    st.session_state.pop("mb_editing_id", None)
                    st.rerun()

        # ---- Edit form ----
        if editing_id == bid and status in OPEN_STATUSES:
            st.info(EDIT_RULE_NOTE)
            with st.form(f"edit_form_{bid}"):
                f1, f2, f3, f4 = st.columns([1.2, 1, 1, 1])
                new_date = f1.date_input("Date", value=b["start_at"].date(), format="DD/MM/YYYY", key="edit_date")
                new_start_t = f2.time_input("Start time", value=b["start_at"].time(), step=1800, key="edit_start")
                new_end_t = f3.time_input("End time", value=b["end_at"].time(), step=1800, key="edit_end")
                new_att = f4.number_input(
                    "Attendees",
                    min_value=1,
                    max_value=int(b["resource_capacity"]),
                    value=min(int(b["attendees"]), int(b["resource_capacity"])),
                    step=1,
                    key="edit_attendees",
                )
                with st.container(horizontal=True):
                    save_clicked = st.form_submit_button("Save changes", type="primary")
                    close_clicked = st.form_submit_button("Discard")

            if close_clicked:
                st.session_state.pop("mb_editing_id", None)
                st.rerun()

            if save_clicked:
                new_start = datetime.combine(new_date, new_start_t)
                new_end = datetime.combine(new_date, new_end_t)
                if new_end <= new_start:
                    st.error("The end time must be after the start time.")
                else:
                    try:
                        actions.update_user_booking(
                            conn,
                            user,
                            bid,
                            start_at=new_start,
                            end_at=new_end,
                            attendees=int(new_att),
                        )
                        st.session_state.pop("mb_editing_id", None)
                        st.session_state["mb_feedback"] = f"Updated booking #{bid} for {b['resource_name']}."
                        st.rerun()
                    except BookingClashError as exc:
                        st.error(str(exc))
                    except (ServiceError, NotFoundError, PermissionDeniedError) as exc:
                        st.error(str(exc))
                    except psycopg.Error:
                        db.reset_connection()
                        st.error(DB_UNAVAILABLE)

        # ---- Cancel confirmation ----
        if cancelling_id == bid and status in CANCELLABLE_STATUSES:
            if status != WAITLISTED and actions.is_late_cancellation(b["start_at"]):
                st.warning(
                    "Warning: this booking starts within 24 hours, so cancelling it will be recorded as a late cancellation."
                )
            st.markdown(f"Are you sure you want to cancel **{b['resource_name']}** on **{date_str} ({time_str})**?")
            with st.container(horizontal=True):
                if st.button("Confirm cancellation", key=f"confirm_cancel_{bid}", type="primary"):
                    try:
                        actions.cancel_user_booking(conn, user, bid)
                        st.session_state.pop("mb_cancelling_id", None)
                        st.session_state["mb_feedback"] = f"Cancelled booking #{bid} for {b['resource_name']}."
                        st.rerun()
                    except ServiceError as exc:
                        st.error(str(exc))
                    except psycopg.Error:
                        db.reset_connection()
                        st.error(DB_UNAVAILABLE)
                if st.button("Keep booking", key=f"keep_booking_{bid}"):
                    st.session_state.pop("mb_cancelling_id", None)
                    st.rerun()
