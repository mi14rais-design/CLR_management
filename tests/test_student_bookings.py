"""Tests for Piece 2: Student My Bookings page (list, filter, edit, conflict, cancel).

Written before the implementation (TDD). Uses rolled-back PostgreSQL transactions
via the `conn` fixture so the live clr database stays untouched.
"""
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.errors import BookingClashError, PermissionDeniedError, ValidationError
from src.services import booking_service as bs

APP = str(Path(__file__).parent.parent / "student_portal" / "app.py")


@pytest.fixture
def portal_conn(conn, monkeypatch):
    """Route student_portal DB calls through the rolled-back test connection."""
    monkeypatch.setattr("student_portal.db.get_connection", lambda: conn)
    monkeypatch.setattr("student_portal.db.commit", lambda _c: None)
    monkeypatch.setattr("student_portal.db.rollback", lambda _c: None)
    return conn


def _future_day(offset_days=3):
    return date.today() + timedelta(days=offset_days)


def _open_app_as(user):
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["user"] = user
    return at.run()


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


def test_student_bookings_query_is_strictly_scoped_to_session_user(portal_conn, ids):
    from student_portal import queries

    other_student = portal_conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id) "
        "VALUES ('TEST-U2', 'Other Student', 'other.student@test.invalid', 'hash', 'student', %s, %s) "
        "RETURNING id",
        (ids["dept"], ids["course"]),
    ).fetchone()["id"]

    day = _future_day(4)
    own = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(11, 0)),
        reason="My own revision",
    )
    other = bs.create_booking(
        portal_conn,
        user_id=other_student,
        resource_id=ids["lab"],
        start_at=datetime.combine(day, time(12, 0)),
        end_at=datetime.combine(day, time(13, 0)),
        reason="Private other work",
    )

    rows = queries.student_bookings(portal_conn, ids["student"])
    row_ids = {r["id"] for r in rows}
    assert own["id"] in row_ids
    assert other["id"] not in row_ids
    assert all(r["user_id"] == ids["student"] for r in rows)


def test_student_bookings_filters_by_status_type_date_and_keyword(portal_conn, ids):
    from student_portal import queries

    day1 = _future_day(4)
    day2 = _future_day(6)
    b1 = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day1, time(9, 0)),
        end_at=datetime.combine(day1, time(10, 0)),
        reason="Dissertation prep",
    )
    b2 = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["lab"],
        start_at=datetime.combine(day2, time(14, 0)),
        end_at=datetime.combine(day2, time(15, 0)),
        reason="Model training",
    )
    bs.cancel_booking(portal_conn, b2["id"])

    by_status = queries.student_bookings(portal_conn, ids["student"], status="cancelled")
    assert [r["id"] for r in by_status] == [b2["id"]]

    by_type = queries.student_bookings(portal_conn, ids["student"], resource_type="study_room")
    assert [r["id"] for r in by_type] == [b1["id"]]

    by_date = queries.student_bookings(portal_conn, ids["student"], date_from=day2, date_to=day2)
    assert [r["id"] for r in by_date] == [b2["id"]]

    by_search = queries.student_bookings(portal_conn, ids["student"], search="Dissertation")
    assert [r["id"] for r in by_search] == [b1["id"]]


def test_student_cannot_edit_or_cancel_another_students_booking(portal_conn, ids):
    from student_portal.actions import cancel_user_booking, update_user_booking

    other_student = portal_conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id) "
        "VALUES ('TEST-U3', 'Third Student', 'third.student@test.invalid', 'hash', 'student', %s, %s) "
        "RETURNING id",
        (ids["dept"], ids["course"]),
    ).fetchone()["id"]
    day = _future_day(5)
    other_booking = bs.create_booking(
        portal_conn,
        user_id=other_student,
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(11, 0)),
    )

    student_user = {"id": ids["student"], "role": "student", "full_name": "Test Student"}
    with pytest.raises(PermissionDeniedError):
        update_user_booking(
            portal_conn,
            student_user,
            other_booking["id"],
            start_at=datetime.combine(day, time(11, 0)),
            end_at=datetime.combine(day, time(12, 0)),
            attendees=1,
        )
    with pytest.raises(PermissionDeniedError):
        cancel_user_booking(portal_conn, student_user, other_booking["id"])


def test_update_booking_detects_clash_and_preserves_original(portal_conn, ids):
    from student_portal.actions import update_user_booking

    day = _future_day(5)
    b1 = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(11, 0)),
    )
    b2 = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(13, 0)),
        end_at=datetime.combine(day, time(14, 0)),
    )
    student_user = {"id": ids["student"], "role": "student", "full_name": "Test Student"}

    with pytest.raises(BookingClashError, match="already booked"):
        update_user_booking(
            portal_conn,
            student_user,
            b2["id"],
            start_at=datetime.combine(day, time(10, 0)),
            end_at=datetime.combine(day, time(11, 0)),
            attendees=1,
        )
    assert bs.get_booking(portal_conn, b2["id"])["start_at"] == datetime.combine(day, time(13, 0))
    assert bs.get_booking(portal_conn, b1["id"])["status"] == "confirmed"


def test_late_cancellation_warning_helper_matches_24_hour_rule():
    from student_portal.actions import is_late_cancellation

    now = datetime(2099, 12, 1, 10, 0)
    assert is_late_cancellation(datetime(2099, 12, 1, 18, 0), now=now) is True
    assert is_late_cancellation(datetime(2099, 12, 2, 9, 59), now=now) is True
    assert is_late_cancellation(datetime(2099, 12, 2, 10, 0), now=now) is False


def test_my_bookings_page_shows_only_logged_in_student_and_hides_other_students(portal_conn, ids):
    other_student = portal_conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id) "
        "VALUES ('TEST-U4', 'Secret Peer', 'secret.peer@test.invalid', 'hash', 'student', %s, %s) "
        "RETURNING id",
        (ids["dept"], ids["course"]),
    ).fetchone()["id"]
    day = _future_day(5)
    bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(11, 0)),
        reason="My visible study slot",
    )
    bs.create_booking(
        portal_conn,
        user_id=other_student,
        resource_id=ids["lab"],
        start_at=datetime.combine(day, time(12, 0)),
        end_at=datetime.combine(day, time(13, 0)),
        reason="Hidden peer slot",
    )

    at = _open_app_as({"id": ids["student"], "role": "student", "full_name": "Test Student"})
    at.switch_page("views/my_bookings.py").run()
    assert not at.exception
    text = _all_text(at)
    assert "My visible study slot" in text
    assert "Hidden peer slot" not in text
    assert "Secret Peer" not in text


def test_edit_form_only_offers_times_and_attendees_and_states_rule(portal_conn, ids):
    day = _future_day(5)
    b = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(11, 0)),
        reason="Original reason",
        attendees=2,
    )

    at = _open_app_as({"id": ids["student"], "role": "student", "full_name": "Test Student"})
    at.switch_page("views/my_bookings.py").run()
    at.button(key=f"edit_btn_{b['id']}").click().run()
    assert not at.exception
    text = _all_text(at)
    assert "Resource and reason cannot be changed" in text
    assert at.date_input(key="edit_date")
    assert at.time_input(key="edit_start")
    assert at.time_input(key="edit_end")
    assert at.number_input(key="edit_attendees")


def test_cancel_flow_shows_24h_warning_and_requires_confirmation(portal_conn, ids):
    # Pick a slot within 24 hours from now (respecting 08:00-21:00 opening hours)
    now = datetime.now().replace(second=0, microsecond=0)
    if now.hour < 19:
        start_dt = (now + timedelta(hours=2)).replace(minute=0)
        if start_dt.hour < 8:
            start_dt = start_dt.replace(hour=9, minute=0)
    else:
        tomorrow = date.today() + timedelta(days=1)
        start_dt = datetime.combine(tomorrow, time(9, 0))
    end_dt = start_dt + timedelta(hours=1)

    b = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=start_dt,
        end_at=end_dt,
        reason="Urgent slot",
        now=now - timedelta(minutes=5),
    )

    at = _open_app_as({"id": ids["student"], "role": "student", "full_name": "Test Student"})
    at.switch_page("views/my_bookings.py").run()
    at.button(key=f"cancel_btn_{b['id']}").click().run()
    assert not at.exception
    # Not cancelled yet — confirmation is required first, and 24h warning appears
    assert bs.get_booking(portal_conn, b["id"])["status"] == "confirmed"
    assert "24 hours" in _all_text(at)

    at.button(key=f"confirm_cancel_{b['id']}").click().run()
    assert not at.exception
    assert bs.get_booking(portal_conn, b["id"])["status"] == "cancelled"
