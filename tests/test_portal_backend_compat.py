"""The CLR Portal with the backend's waiting lists and equipment approval.

The portal was written before 'waitlisted' and approvals existed; these tests
check it shows them sensibly: waiting-list entries can be left (not edited)
and aren't counted as bookings, and pending approval is explained.
All data is rolled back (see conftest.py).
"""
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.services import booking_service as bs
from student_portal import actions, queries
from student_portal.constants import STATUS_LABELS

APP = str(Path(__file__).parent.parent / "student_portal" / "app.py")
DAY = date.today() + timedelta(days=5)


def at(hour):
    return datetime.combine(DAY, time(hour, 0))


@pytest.fixture
def portal_conn(conn, monkeypatch):
    monkeypatch.setattr("student_portal.db.get_connection", lambda: conn)
    monkeypatch.setattr("student_portal.db.commit", lambda _c: None)
    monkeypatch.setattr("student_portal.db.rollback", lambda _c: None)
    return conn


@pytest.fixture
def waiting(portal_conn, ids):
    """The TEST staff member holds 10-11; the TEST student waits for it."""
    live = bs.create_booking(portal_conn, user_id=ids["staff"], resource_id=ids["room"],
                             start_at=at(10), end_at=at(11))
    entry = bs.create_booking(portal_conn, user_id=ids["student"], resource_id=ids["room"],
                              start_at=at(10), end_at=at(11), waitlist=True)
    return live, entry


def test_every_status_has_a_label():
    from src.constants import BOOKING_STATUSES
    assert set(STATUS_LABELS) == set(BOOKING_STATUSES)


def test_waiting_list_entries_are_not_counted_as_bookings(portal_conn, ids, waiting):
    summary = queries.student_activity_summary(portal_conn, ids["student"])
    assert (summary["total_made"], summary["active_bookings"], summary["hours_booked"]) == (0, 0, 0)
    assert queries.student_activity_by_resource(portal_conn, ids["student"]) == []
    assert queries.student_activity_weekly(portal_conn, ids["student"]) == []
    # ...but they are listed in My bookings, where they can be left
    rows = queries.student_bookings(portal_conn, ids["student"])
    assert [r["status"] for r in rows] == ["waitlisted"]


def test_leaving_the_waiting_list_through_the_portal(portal_conn, ids, waiting):
    _live, entry = waiting
    student = {"id": ids["student"], "role": "student", "full_name": "Test Student"}
    actions.cancel_user_booking(portal_conn, student, entry["id"])
    assert bs.get_booking(portal_conn, entry["id"])["status"] == "cancelled"


def test_cancelling_through_the_portal_promotes_the_waiting_list(portal_conn, ids, waiting):
    live, entry = waiting
    staff = {"id": ids["staff"], "role": "staff", "full_name": "Test Staff"}
    actions.cancel_user_booking(portal_conn, staff, live["id"])
    assert bs.get_booking(portal_conn, entry["id"])["status"] == "confirmed"


def test_my_bookings_offers_leave_waiting_list_but_no_edit(portal_conn, ids, waiting):
    _live, entry = waiting
    app = AppTest.from_file(APP, default_timeout=30)
    app.session_state["user"] = {"id": ids["student"], "role": "student", "full_name": "Test Student"}
    app.run()
    app.switch_page("views/my_bookings.py").run()
    assert not app.exception
    labels = {b.label for b in app.button}
    assert "Leave waiting list" in labels
    assert f"edit_btn_{entry['id']}" not in {b.key for b in app.button}
    assert "Waitlisted" in "\n".join(e.proto.body for e in app.get("html"))


def test_student_equipment_booking_through_the_portal_is_pending(portal_conn, ids):
    camera = portal_conn.execute(
        "INSERT INTO resources (name, resource_type, department_id, location, capacity) "
        "VALUES ('TEST Camera', 'equipment', %s, 'Test Building', 1) RETURNING id",
        (ids["dept"],),
    ).fetchone()["id"]
    student = {"id": ids["student"], "role": "student", "full_name": "Test Student"}
    created = actions.create_user_booking(portal_conn, student, resource_id=camera,
                                          start_at=at(14), end_at=at(15))
    assert created["status"] == "pending"
