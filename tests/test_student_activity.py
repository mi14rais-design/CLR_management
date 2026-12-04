"""Tests for Piece 5: Student My Activity panel (personal metrics, charts, and privacy).

Written before the implementation (TDD). Uses rolled-back PostgreSQL transactions
via `conn` so the live clr database stays untouched.
"""
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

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


def _all_text(at):
    parts = (
        [e.value for e in at.markdown]
        + [e.value for e in at.title]
        + [e.value for e in at.caption]
        + [e.value for e in at.info]
        + [e.value for e in at.error]
        + [e.proto.body for e in at.get("html")]
    )
    return "\n".join(str(p) for p in parts)


def test_student_activity_summary_counts_own_bookings_hours_and_cancellations_only(portal_conn, ids):
    from student_portal import queries

    other_student = portal_conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id) "
        "VALUES ('TEST-ACT2', 'Peer Activity', 'peer.act@test.invalid', 'hash', 'student', %s, %s) "
        "RETURNING id",
        (ids["dept"], ids["course"]),
    ).fetchone()["id"]

    d1 = _future_day(3)
    d2 = _future_day(10)

    # 2h confirmed + 1h cancelled for TEST student
    bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(d1, time(10, 0)),
        end_at=datetime.combine(d1, time(12, 0)),
    )
    cancelled_b = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["lab"],
        start_at=datetime.combine(d2, time(14, 0)),
        end_at=datetime.combine(d2, time(15, 0)),
    )
    bs.cancel_booking(portal_conn, cancelled_b["id"])

    # Another student's 4h booking MUST NOT leak into TEST student's metrics
    bs.create_booking(
        portal_conn,
        user_id=other_student,
        resource_id=ids["lab"],
        start_at=datetime.combine(d1, time(9, 0)),
        end_at=datetime.combine(d1, time(13, 0)),
    )

    summary = queries.student_activity_summary(portal_conn, ids["student"])
    assert summary["total_made"] == 2
    assert summary["active_bookings"] == 1
    assert summary["hours_booked"] == pytest.approx(2.0)
    assert summary["cancelled"] == 1
    assert summary["upcoming"] == 1

    by_res = queries.student_activity_by_resource(portal_conn, ids["student"])
    assert len(by_res) == 1
    assert by_res[0]["resource_name"] == "TEST Study Room"
    assert by_res[0]["bookings"] == 1
    assert by_res[0]["hours"] == pytest.approx(2.0)

    weekly = queries.student_activity_weekly(portal_conn, ids["student"])
    assert sum(w["bookings"] for w in weekly) == 1
    assert sum(w["cancelled"] for w in weekly) == 1


def test_student_activity_empty_state_has_zeros(portal_conn, ids):
    from student_portal import queries

    summary = queries.student_activity_summary(portal_conn, ids["student"])
    assert summary["total_made"] == 0
    assert summary["active_bookings"] == 0
    assert summary["hours_booked"] == 0.0
    assert summary["cancelled"] == 0
    assert queries.student_activity_by_resource(portal_conn, ids["student"]) == []
    assert queries.student_activity_weekly(portal_conn, ids["student"]) == []


def test_my_activity_page_renders_own_charts_and_empty_state(portal_conn, ids):
    # Empty state first
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["user"] = {"id": ids["student"], "role": "student", "full_name": "Test Student"}
    at.run()
    at.switch_page("views/my_activity.py").run()
    assert not at.exception
    assert "No bookings recorded yet" in _all_text(at)

    # Now add a booking for this student and verify charts/metrics render
    day = _future_day(5)
    bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(12, 0)),
    )
    at2 = AppTest.from_file(APP, default_timeout=30)
    at2.session_state["user"] = {"id": ids["student"], "role": "student", "full_name": "Test Student"}
    at2.run()
    at2.switch_page("views/my_activity.py").run()
    assert not at2.exception
    text = _all_text(at2)
    assert "2.0" in text
    assert "TEST Study Room" in text
    assert "Bookings by resource" in text
    assert "Weekly bookings" in text
