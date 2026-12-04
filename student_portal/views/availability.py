"""Find Availability page: search free resources for a time slot, book one or join the
waiting list for one that is taken, and inspect daily free slots."""
from datetime import date, datetime, time, timedelta
from html import escape

import psycopg
import streamlit as st

from src.errors import BookingClashError, PermissionDeniedError, ServiceError, ValidationError
from src.services import booking_service as bs
from src.services import resource_service as rs
from student_portal import actions, db, session
from student_portal.constants import (
    CLOSING_HOUR,
    DB_UNAVAILABLE,
    MAX_REASON_LENGTH,
    OPENING_HOUR,
    PENDING_APPROVAL_NOTE,
    RESOURCE_TYPES,
    TYPE_LABELS,
    WAITLISTED,
)
from student_portal.roles import get_role_pages
from student_portal.sidebar import sidebar

user = session.current_user()
pages = get_role_pages(user["role"])
sidebar(user, pages, current_title="Find availability")

st.title("Find availability")
st.caption(
    f"Search active resources that are free within opening hours ({OPENING_HOUR:02d}:00–{CLOSING_HOUR:02d}:00) "
    "and book a slot directly."
)

conn = db.get_connection()

now = datetime.now()
default_day = date.today() if now.hour < CLOSING_HOUR - 1 else date.today() + timedelta(days=1)

# ---- 1. Search criteria ----
with st.container(border=True):
    c1, c2, c3, c4, c5 = st.columns([1.2, 0.9, 0.9, 1.1, 0.8])
    search_day = c1.date_input(
        "Date",
        value=default_day,
        min_value=date.today(),
        format="DD/MM/YYYY",
        key="avail_date",
    )
    start_t = c2.time_input("Start time", value=time(10, 0), step=1800, key="avail_start")
    end_t = c3.time_input("End time", value=time(11, 0), step=1800, key="avail_end")
    type_choice = c4.selectbox(
        "Resource type",
        ["all", *RESOURCE_TYPES],
        format_func=lambda t: "All types" if t == "all" else TYPE_LABELS.get(t, t),
        key="avail_type",
    )
    min_cap = c5.number_input("Min seats", min_value=1, max_value=100, value=1, step=1, key="avail_min_cap")

feedback = st.session_state.pop("avail_feedback", None)
if feedback:
    st.success(feedback)

start_dt = datetime.combine(search_day, start_t)
end_dt = datetime.combine(search_day, end_t)

# ---- 2. Available resources for the requested slot ----
st.subheader("Available for your selected slot")
available = []
slot_valid = True
try:
    available = bs.find_available_resources(
        conn,
        start_dt,
        end_dt,
        resource_type=None if type_choice == "all" else type_choice,
        min_capacity=int(min_cap),
    )
except ValidationError as exc:
    slot_valid = False
    st.error(str(exc))
except psycopg.Error:
    db.reset_connection()
    st.error(DB_UNAVAILABLE)
    st.stop()

if slot_valid:
    if not available:
        st.html('<div class="clr-empty">No active resources match that time window and capacity. Try another time or see daily free slots below.</div>')
    else:
        booking_rid = st.session_state.get("avail_booking_rid")
        for r in available:
            rid = r["id"]
            type_label = TYPE_LABELS.get(r["resource_type"], r["resource_type"])
            loc = r["location"] or "Campus"
            with st.container(border=True):
                st.html(
                    '<div class="clr-booking-top">'
                    f'<div><div class="clr-booking-title">{escape(r["name"])}</div>'
                    f'<div class="clr-booking-meta">'
                    f'{escape(type_label)} · {escape(loc)} · Capacity {r["capacity"]}'
                    "</div></div>"
                    f'<div><span class="clr-badge clr-status-confirmed">Available {start_t:%H:%M}–{end_t:%H:%M}</span></div>'
                    "</div>"
                )
                if st.button("Book this resource", key=f"book_avail_{rid}", type="primary" if booking_rid == rid else "secondary"):
                    st.session_state["avail_booking_rid"] = rid
                    st.session_state.pop("avail_wait_rid", None)
                    st.rerun()

                if booking_rid == rid:
                    with st.form(f"book_form_{rid}"):
                        st.markdown(f"**Booking {r['name']}** on **{search_day:%a %d %b %Y} ({start_t:%H:%M}–{end_t:%H:%M})**")
                        f1, f2 = st.columns([1, 2])
                        attendees = f1.number_input(
                            "Attendees",
                            min_value=1,
                            max_value=int(r["capacity"]),
                            value=min(int(min_cap), int(r["capacity"])),
                            step=1,
                            key="new_attendees",
                        )
                        reason = f2.text_input(
                            "Reason (optional)",
                            max_chars=MAX_REASON_LENGTH,
                            key="new_reason",
                        )
                        with st.container(horizontal=True):
                            submit_book = st.form_submit_button("Confirm booking", type="primary")
                            cancel_book = st.form_submit_button("Close")

                    if cancel_book:
                        st.session_state.pop("avail_booking_rid", None)
                        st.rerun()

                    if submit_book:
                        try:
                            created = actions.create_user_booking(
                                conn,
                                user,
                                resource_id=rid,
                                start_at=start_dt,
                                end_at=end_dt,
                                reason=reason,
                                attendees=int(attendees),
                            )
                            st.session_state.pop("avail_booking_rid", None)
                            st.session_state["avail_feedback"] = (
                                f"Booked {r['name']} (#{created['id']}) on {search_day:%a %d %b %Y} "
                                f"from {start_t:%H:%M} to {end_t:%H:%M}."
                                + (f" {PENDING_APPROVAL_NOTE}" if created["status"] == "pending" else "")
                            )
                            st.rerun()
                        except BookingClashError as exc:
                            st.error(str(exc))
                        except (ServiceError, PermissionDeniedError) as exc:
                            st.error(str(exc))
                        except psycopg.Error:
                            db.reset_connection()
                            st.error(DB_UNAVAILABLE)

# ---- 2b. Taken at that time: join the waiting list ----
if slot_valid:
    free_ids = {r["id"] for r in available}
    try:
        taken = [
            r for r in rs.list_resources(
                conn, resource_type=None if type_choice == "all" else type_choice, active_only=True
            )
            if r["id"] not in free_ids and r["capacity"] >= int(min_cap)
        ]
    except psycopg.Error:
        db.reset_connection()
        st.error(DB_UNAVAILABLE)
        st.stop()

    if taken:
        st.subheader("Booked at that time: join a waiting list")
        st.caption(
            "If the booking holding the slot is cancelled, the person who has waited longest gets it "
            "automatically. You can leave the waiting list from My bookings."
        )
        waiting_rid = st.session_state.get("avail_wait_rid")
        for r in taken:
            rid = r["id"]
            type_label = TYPE_LABELS.get(r["resource_type"], r["resource_type"])
            loc = r["location"] or "Campus"
            with st.container(border=True):
                st.html(
                    '<div class="clr-booking-top">'
                    f'<div><div class="clr-booking-title">{escape(r["name"])}</div>'
                    f'<div class="clr-booking-meta">'
                    f'{escape(type_label)} · {escape(loc)} · Capacity {r["capacity"]}'
                    "</div></div>"
                    f'<div><span class="clr-badge clr-status-waitlisted">Booked {start_t:%H:%M}–{end_t:%H:%M}</span></div>'
                    "</div>"
                )
                if st.button("Join waiting list", key=f"wait_avail_{rid}",
                             type="primary" if waiting_rid == rid else "secondary"):
                    st.session_state["avail_wait_rid"] = rid
                    st.session_state.pop("avail_booking_rid", None)
                    st.rerun()

                if waiting_rid == rid:
                    with st.form(f"wait_form_{rid}"):
                        st.markdown(
                            f"**Waiting list for {r['name']}** on "
                            f"**{search_day:%a %d %b %Y} ({start_t:%H:%M}–{end_t:%H:%M})**"
                        )
                        w1, w2 = st.columns([1, 2])
                        wait_attendees = w1.number_input(
                            "Attendees",
                            min_value=1,
                            max_value=int(r["capacity"]),
                            value=min(int(min_cap), int(r["capacity"])),
                            step=1,
                            key="wait_attendees",
                        )
                        wait_reason = w2.text_input("Reason (optional)", max_chars=MAX_REASON_LENGTH, key="wait_reason")
                        with st.container(horizontal=True):
                            submit_wait = st.form_submit_button("Join waiting list", type="primary")
                            close_wait = st.form_submit_button("Close")

                    if close_wait:
                        st.session_state.pop("avail_wait_rid", None)
                        st.rerun()

                    if submit_wait:
                        try:
                            created = actions.create_user_booking(
                                conn,
                                user,
                                resource_id=rid,
                                start_at=start_dt,
                                end_at=end_dt,
                                reason=wait_reason,
                                attendees=int(wait_attendees),
                                waitlist=True,
                            )
                            st.session_state.pop("avail_wait_rid", None)
                            if created["status"] == WAITLISTED:
                                st.session_state["avail_feedback"] = (
                                    f"You joined the waiting list for {r['name']} on {search_day:%a %d %b %Y} "
                                    f"({start_t:%H:%M}–{end_t:%H:%M}). You are number "
                                    f"{created['waitlist_position']} in the queue (booking #{created['id']})."
                                )
                            else:  # the slot freed up in the meantime, so it was booked straight away
                                st.session_state["avail_feedback"] = (
                                    f"The slot is free now, so {r['name']} is booked for you (#{created['id']})."
                                    + (f" {PENDING_APPROVAL_NOTE}" if created["status"] == "pending" else "")
                                )
                            st.rerun()
                        except ServiceError as exc:
                            st.error(str(exc))
                        except psycopg.Error:
                            db.reset_connection()
                            st.error(DB_UNAVAILABLE)

# ---- 3. Daily free slots per resource ----
st.divider()
st.subheader(f"Free slots on {search_day:%a %d %b %Y}")

try:
    all_active = rs.list_resources(conn, active_only=True)
except psycopg.Error:
    db.reset_connection()
    st.error(DB_UNAVAILABLE)
    st.stop()

if all_active:
    res_by_id = {r["id"]: r for r in all_active}
    selected_rid = st.selectbox(
        "Choose a resource to view all free periods for this day",
        options=list(res_by_id),
        format_func=lambda rid: f"{res_by_id[rid]['name']} ({TYPE_LABELS.get(res_by_id[rid]['resource_type'], '')}, cap {res_by_id[rid]['capacity']})",
        key="avail_slots_resource",
    )
    try:
        slots = bs.free_slots(conn, selected_rid, search_day)
    except ServiceError as exc:
        st.error(str(exc))
        slots = []
    except psycopg.Error:
        db.reset_connection()
        st.error(DB_UNAVAILABLE)
        slots = []

    if not slots:
        st.html('<div class="clr-empty">This resource is fully booked for the entire day.</div>')
    else:
        pills = []
        for s_start, s_end in slots:
            hrs = (s_end - s_start).total_seconds() / 3600
            pills.append(
                f'<div class="clr-card" style="padding:12px">'
                f'<div class="clr-card-label">Open window</div>'
                f'<div class="clr-card-value" style="font-size:18px">{s_start:%H:%M}–{s_end:%H:%M}</div>'
                f'<div class="clr-note">{hrs:.1f} hours free</div></div>'
            )
        st.html(f'<div class="clr-cards">{"".join(pills)}</div>')
