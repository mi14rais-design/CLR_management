"""Tests for Piece 3: Find Availability page and creating bookings from free slots.

Written before the implementation (TDD). Uses rolled-back PostgreSQL transactions
via `conn` so the live clr database stays untouched.
"""
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.errors import BookingClashError, PermissionDeniedError
from src.services import booking_service as bs

APP = str(Path(__file__).parent.parent / "student_portal" / "app.py")


@pytest.fixture
def portal_conn(conn, monkeypatch):
    """Route student_portal DB calls through the rolled-back test connection."""
    monkeypatch.setattr("student_portal.db.get_connection", lambda: conn)
    monkeypatch.setattr("student_portal.db.commit", lambda _c: None)
    monkeypatch.setattr("student_portal.db.rollback", lambda _c: None)
    return conn


def _future_day(offset_days=4):
    return date.today() + timedelta(days=offset_days)


def _open_availability_as(user):
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["user"] = user
    at.run()
    at.switch_page("views/availability.py").run()
    return at


def _all_text(at):
    parts = (
        [e.value for e in at.markdown]
        + [e.value for e in at.title]
        + [e.value for e in at.caption]
        + [e.value for e in at.info]
        + [e.value for e in at.warning]
        + [e.value for e in at.error]
        + [e.value for e in at.success]
        + [e.proto.body for e in at.get("html")]
    )
    return "\n".join(str(p) for p in parts)


def test_availability_page_lists_free_resources_and_hides_booked_ones(portal_conn, ids):
    day = _future_day(5)
    # Book TEST Study Room from 10:00 to 12:00; TEST Lab stays free
    bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(12, 0)),
    )

    at = _open_availability_as({"id": ids["student"], "role": "student", "full_name": "Test Student"})
    at.date_input(key="avail_date").set_value(day)
    at.time_input(key="avail_start").set_value(time(10, 0))
    at.time_input(key="avail_end").set_value(time(11, 0))
    at.run()

    assert not at.exception
    text = _all_text(at)
    assert "TEST Lab" in text
    assert f"book_avail_{ids['room']}" not in [b.key for b in at.button]
    assert f"book_avail_{ids['lab']}" in [b.key for b in at.button]


def test_availability_page_validates_bad_time_window(portal_conn, ids):
    day = _future_day(5)
    at = _open_availability_as({"id": ids["student"], "role": "student", "full_name": "Test Student"})
    at.date_input(key="avail_date").set_value(day)
    at.time_input(key="avail_start").set_value(time(14, 0))
    at.time_input(key="avail_end").set_value(time(13, 0))
    at.run()

    assert not at.exception
    assert "end time must be after the start time" in _all_text(at).lower()


def test_availability_page_can_book_a_free_resource(portal_conn, ids):
    day = _future_day(6)
    at = _open_availability_as({"id": ids["student"], "role": "student", "full_name": "Test Student"})
    at.date_input(key="avail_date").set_value(day)
    at.time_input(key="avail_start").set_value(time(10, 0))
    at.time_input(key="avail_end").set_value(time(12, 0))
    at.run()

    at.button(key=f"book_avail_{ids['room']}").click().run()
    at.text_input(key="new_reason").input("Team sprint planning")
    at.number_input(key="new_attendees").set_value(3)
    at.button(key=f"FormSubmitter:book_form_{ids['room']}-Confirm booking").click().run()

    assert not at.exception
    created = bs.list_bookings(portal_conn, user_id=ids["student"], date_from=day, date_to=day)
    assert len(created) == 1
    assert created[0]["resource_id"] == ids["room"]
    assert created[0]["reason"] == "Team sprint planning"
    assert created[0]["attendees"] == 3


def test_student_cannot_create_booking_for_another_user_via_actions(portal_conn, ids):
    from student_portal.actions import create_user_booking

    other_student = portal_conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id) "
        "VALUES ('TEST-U5', 'Peer Five', 'peer.five@test.invalid', 'hash', 'student', %s, %s) "
        "RETURNING id",
        (ids["dept"], ids["course"]),
    ).fetchone()["id"]
    day = _future_day(6)
    student_user = {"id": ids["student"], "role": "student", "full_name": "Test Student"}

    with pytest.raises(PermissionDeniedError):
        create_user_booking(
            portal_conn,
            student_user,
            target_user_id=other_student,
            resource_id=ids["room"],
            start_at=datetime.combine(day, time(10, 0)),
            end_at=datetime.combine(day, time(11, 0)),
        )


def test_create_booking_raises_clash_when_slot_taken(portal_conn, ids):
    from student_portal.actions import create_user_booking

    day = _future_day(6)
    student_user = {"id": ids["student"], "role": "student", "full_name": "Test Student"}
    create_user_booking(
        portal_conn,
        student_user,
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(12, 0)),
    )
    with pytest.raises(BookingClashError, match="already booked"):
        create_user_booking(
            portal_conn,
            student_user,
            resource_id=ids["room"],
            start_at=datetime.combine(day, time(11, 0)),
            end_at=datetime.combine(day, time(13, 0)),
        )


def test_availability_page_shows_daily_free_slots_for_selected_resource(portal_conn, ids):
    day = _future_day(7)
    bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(12, 0)),
    )

    at = _open_availability_as({"id": ids["student"], "role": "student", "full_name": "Test Student"})
    at.date_input(key="avail_date").set_value(day)
    at.selectbox(key="avail_slots_resource").set_value(ids["room"]).run()

    assert not at.exception
    text = _all_text(at)
    assert "08:00–10:00" in text
    assert "12:00–21:00" in text
