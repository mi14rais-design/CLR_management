"""Admin-only Students tab: search students and view, book, edit, or cancel on their behalf.

Respects src.services.auth_service permission rules (`require_can_view_users`,
`booking_owner`, and `check_change_booking`), so only admins can open this page.
"""
from datetime import date, datetime, time, timedelta
from html import escape

import psycopg
import streamlit as st

from src.errors import BookingClashError, NotFoundError, PermissionDeniedError, ServiceError
from src.services import auth_service
from src.services import resource_service as rs
from student_portal import actions, db, queries, session
from student_portal.constants import (
    CLOSING_HOUR,
    DB_UNAVAILABLE,
    EDIT_RULE_NOTE,
    MAX_REASON_LENGTH,
    CANCELLABLE_STATUSES,
    OPEN_STATUSES,
    WAITLISTED,
    status_note,
    status_text,
    TYPE_LABELS,
)
from student_portal.roles import get_role_pages
from student_portal.sidebar import sidebar

user = session.current_user()
pages = get_role_pages(user["role"])
sidebar(user, pages, current_title="Students")

st.title("Students")
st.caption("Admin only: search students and manage bookings on their behalf.")

try:
    auth_service.require_can_view_users(user)
except PermissionDeniedError as exc:
    st.error(str(exc))
    st.stop()

conn = db.get_connection()

# ---- 1. Search and select student ----
search_term = st.text_input(
    "Search students",
    help="Filter by university ID, name, email, or course code.",
    key="stu_search",
)

try:
    students = queries.search_students(conn, user, search=search_term)
except PermissionDeniedError as exc:
    st.error(str(exc))
    st.stop()
except psycopg.Error:
    db.reset_connection()
    st.error(DB_UNAVAILABLE)
    st.stop()

if not students:
    st.html('<div class="clr-empty">No student accounts match your search.</div>')
    st.stop()

students_by_id = {s["id"]: s for s in students}
selected_sid = st.selectbox(
    f"Select student ({len(students)} found)",
    options=list(students_by_id),
    format_func=lambda sid: (
        f"{students_by_id[sid]['full_name']} ({students_by_id[sid]['university_id']}"
        + (f" · {students_by_id[sid]['course_code']}" if students_by_id[sid]["course_code"] else "")
        + ")"
    ),
    key="stu_select",
)
student = students_by_id[selected_sid]

enrol_label = "Enrolled" if student["enrolled"] else "Withdrawn / Not enrolled"
st.html(
    '<div class="clr-cards">'
    f'<div class="clr-card"><div class="clr-card-label">Student</div>'
    f'<div class="clr-card-value">{escape(student["full_name"])}</div>'
    f'<div class="clr-note">{escape(student["university_id"])} · {escape(enrol_label)}</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Email</div>'
    f'<div class="clr-card-value" style="font-size:16px">{escape(student["email"])}</div>'
    f'<div class="clr-note">{escape(student["department"])}</div></div>'
    f'<div class="clr-card"><div class="clr-card-label">Course</div>'
    f'<div class="clr-card-value">{escape(student["course_code"] or "—")}</div>'
    f'<div class="clr-note">{escape(student["course_name"] or "")}</div></div>'
    "</div>"
)

feedback = st.session_state.pop("stu_feedback", None)
if feedback:
    st.success(feedback)

# ---- 2. Create booking on student's behalf ----
try:
    active_resources = rs.list_resources(conn, active_only=True)
except psycopg.Error:
    db.reset_connection()
    st.error(DB_UNAVAILABLE)
    st.stop()

if active_resources and student["enrolled"]:
    with st.expander("Book a resource on this student's behalf"):
        res_map = {r["id"]: r for r in active_resources}
        now = datetime.now()
        default_day = date.today() if now.hour < CLOSING_HOUR - 1 else date.today() + timedelta(days=1)
        with st.form("adm_new_booking_form"):
            r1, r2 = st.columns([1.4, 0.8])
            chosen_rid = r1.selectbox(
                "Resource",
                options=list(res_map),
                format_func=lambda rid: (
                    f"{res_map[rid]['name']} ({TYPE_LABELS.get(res_map[rid]['resource_type'], '')}, "
                    f"cap {res_map[rid]['capacity']})"
                ),
                key="adm_new_resource",
            )
            new_att = r2.number_input("Attendees", min_value=1, max_value=100, value=1, step=1, key="adm_new_att")
            t1, t2, t3 = st.columns([1.2, 1, 1])
            new_day = t1.date_input("Date", value=default_day, min_value=date.today(), format="DD/MM/YYYY", key="adm_new_date")
            new_start_t = t2.time_input("Start time", value=time(10, 0), step=1800, key="adm_new_start")
            new_end_t = t3.time_input("End time", value=time(11, 0), step=1800, key="adm_new_end")
            new_reason = st.text_input("Reason (optional)", max_chars=MAX_REASON_LENGTH, key="adm_new_reason")
            create_submitted = st.form_submit_button("Create booking for student", type="primary")

        if create_submitted:
            new_start = datetime.combine(new_day, new_start_t)
            new_end = datetime.combine(new_day, new_end_t)
            if new_end <= new_start:
                st.error("The end time must be after the start time.")
            else:
                try:
                    created = actions.create_user_booking(
                        conn,
                        user,
                        target_user_id=selected_sid,
                        resource_id=chosen_rid,
                        start_at=new_start,
                        end_at=new_end,
                        reason=new_reason,
                        attendees=int(new_att),
                    )
                    st.session_state["stu_feedback"] = (
                        f"Created booking #{created['id']} for {student['full_name']}."
                        + (" It is pending approval (student equipment booking)."
                           if created["status"] == "pending" else "")
                    )
                    st.rerun()
                except (BookingClashError, ServiceError, PermissionDeniedError) as exc:
                    st.error(str(exc))
                except psycopg.Error:
                    db.reset_connection()
                    st.error(DB_UNAVAILABLE)
elif not student["enrolled"]:
    st.info("This student is withdrawn/not enrolled, so new bookings cannot be created for them.")

# ---- 3. Student's bookings ----
st.subheader(f"Bookings for {student['full_name']}")
try:
    bookings = queries.admin_student_bookings(conn, user, selected_sid)
except (PermissionDeniedError, psycopg.Error) as exc:
    if isinstance(exc, psycopg.Error):
        db.reset_connection()
        st.error(DB_UNAVAILABLE)
    else:
        st.error(str(exc))
    st.stop()

if not bookings:
    st.html('<div class="clr-empty">This student has no bookings yet.</div>')
    st.stop()

editing_id = st.session_state.get("adm_editing_id")
cancelling_id = st.session_state.get("adm_cancelling_id")

for b in bookings:
    bid = b["id"]
    status = b["status"]
    status_label = status_text(b)
    note = status_note(b)
    note_html = f'<br><em>{escape(note)}</em>' if note else ''
    type_label = TYPE_LABELS.get(b["resource_type"], b["resource_type"])
    date_str = f"{b['start_at']:%a %d %b %Y}"
    time_str = f"{b['start_at']:%H:%M}–{b['end_at']:%H:%M}"
    reason_str = b["reason"] or "No reason recorded"

    with st.container(border=True):
        st.html(
            '<div class="clr-booking-top">'
            f'<div><div class="clr-booking-title">{escape(b["resource_name"])}</div>'
            f'<div class="clr-booking-meta">'
            f'{escape(type_label)} · <strong>{escape(date_str)}</strong> · {escape(time_str)} · '
            f'{b["attendees"]} / {b["resource_capacity"]} attendees<br>'
            f'Reason: {escape(reason_str)}{note_html}'
            f"</div></div>"
            f'<div><span class="clr-badge clr-status-{escape(status)}">{escape(status_label)}</span></div>'
            "</div>"
        )

        if status in CANCELLABLE_STATUSES:
            with st.container(horizontal=True):
                if status in OPEN_STATUSES and st.button("Edit / Reschedule", key=f"adm_edit_btn_{bid}"):
                    st.session_state["adm_editing_id"] = bid
                    st.session_state.pop("adm_cancelling_id", None)
                    st.rerun()
                cancel_text = "Leave waiting list" if status == WAITLISTED else "Cancel booking"
                if st.button(cancel_text, key=f"adm_cancel_btn_{bid}"):
                    st.session_state["adm_cancelling_id"] = bid
                    st.session_state.pop("adm_editing_id", None)
                    st.rerun()

        if editing_id == bid and status in OPEN_STATUSES:
            st.info(EDIT_RULE_NOTE)
            with st.form(f"adm_edit_form_{bid}"):
                f1, f2, f3, f4 = st.columns([1.2, 1, 1, 1])
                e_date = f1.date_input("Date", value=b["start_at"].date(), format="DD/MM/YYYY", key="adm_edit_date")
                e_start = f2.time_input("Start time", value=b["start_at"].time(), step=1800, key="adm_edit_start")
                e_end = f3.time_input("End time", value=b["end_at"].time(), step=1800, key="adm_edit_end")
                e_att = f4.number_input(
                    "Attendees",
                    min_value=1,
                    max_value=int(b["resource_capacity"]),
                    value=min(int(b["attendees"]), int(b["resource_capacity"])),
                    step=1,
                    key="adm_edit_attendees",
                )
                with st.container(horizontal=True):
                    save_clicked = st.form_submit_button("Save changes", type="primary")
                    discard_clicked = st.form_submit_button("Discard")

            if discard_clicked:
                st.session_state.pop("adm_editing_id", None)
                st.rerun()

            if save_clicked:
                new_start = datetime.combine(e_date, e_start)
                new_end = datetime.combine(e_date, e_end)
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
                            attendees=int(e_att),
                        )
                        st.session_state.pop("adm_editing_id", None)
                        st.session_state["stu_feedback"] = f"Updated booking #{bid} for {student['full_name']}."
                        st.rerun()
                    except (BookingClashError, ServiceError, NotFoundError, PermissionDeniedError) as exc:
                        st.error(str(exc))
                    except psycopg.Error:
                        db.reset_connection()
                        st.error(DB_UNAVAILABLE)

        if cancelling_id == bid and status in CANCELLABLE_STATUSES:
            if status != WAITLISTED and actions.is_late_cancellation(b["start_at"]):
                st.warning(
                    "Warning: this booking starts within 24 hours, so cancelling it will be recorded as a late cancellation."
                )
            st.markdown(f"Cancel **{b['resource_name']}** on **{date_str} ({time_str})** for **{student['full_name']}**?")
            with st.container(horizontal=True):
                if st.button("Confirm cancellation", key=f"adm_confirm_cancel_{bid}", type="primary"):
                    try:
                        actions.cancel_user_booking(conn, user, bid)
                        st.session_state.pop("adm_cancelling_id", None)
                        st.session_state["stu_feedback"] = f"Cancelled booking #{bid} for {student['full_name']}."
                        st.rerun()
                    except (ServiceError, PermissionDeniedError) as exc:
                        st.error(str(exc))
                    except psycopg.Error:
                        db.reset_connection()
                        st.error(DB_UNAVAILABLE)
                if st.button("Keep booking", key=f"adm_keep_booking_{bid}"):
                    st.session_state.pop("adm_cancelling_id", None)
                    st.rerun()
