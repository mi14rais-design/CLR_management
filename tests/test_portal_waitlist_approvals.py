"""BookMySpace: waiting lists and admin approvals.

- Find availability offers "Join waiting list" for resources taken at the
  chosen time; joining shows your place in the queue. Waiting-list entries
  can be left but not edited, and aren't counted in My activity.
- Students' equipment bookings are pending until an admin approves or rejects
  them on the admin-only Approvals page. Staff and admin bookings, and
  bookings an admin makes for a student, don't wait for approval.
All data is rolled back (see conftest.py).
"""
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.constants import BOOKING_STATUSES
from src.errors import PermissionDeniedError
from src.services import booking_service as bs
from student_portal import actions, queries
from student_portal.constants import STATUS_LABELS

APP = str(Path(__file__).parent.parent / "student_portal" / "app.py")
DAY = date.today() + timedelta(days=6)


def at(hour):
    return datetime.combine(DAY, time(hour, 0))


@pytest.fixture
def portal_conn(conn, monkeypatch):
    monkeypatch.setattr("student_portal.db.get_connection", lambda: conn)
    monkeypatch.setattr("student_portal.db.commit", lambda _c: None)
    monkeypatch.setattr("student_portal.db.rollback", lambda _c: None)
    return conn


@pytest.fixture
def users(ids):
    return {
        "student": {"id": ids["student"], "role": "student", "full_name": "Test Student"},
        "staff": {"id": ids["staff"], "role": "staff", "full_name": "Test Staff"},
    }


@pytest.fixture
def admin(portal_conn, ids):
    admin_id = portal_conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id) "
        "VALUES ('TEST-A1', 'Test Admin', 'test.admin@test.invalid', 'hash', 'admin', %s) RETURNING id",
        (ids["dept"],),
    ).fetchone()["id"]
    return {"id": admin_id, "role": "admin", "full_name": "Test Admin"}


@pytest.fixture
def camera(portal_conn, ids):
    return portal_conn.execute(
        "INSERT INTO resources (name, resource_type, department_id, location, capacity) "
        "VALUES ('TEST Camera', 'equipment', %s, 'Test Building', 1) RETURNING id",
        (ids["dept"],),
    ).fetchone()["id"]


def open_page(user, page):
    app = AppTest.from_file(APP, default_timeout=30)
    app.session_state["user"] = user
    app.run()
    app.switch_page(page).run()
    return app


def page_text(app):
    parts = ([e.value for e in app.success] + [e.value for e in app.error] + [e.value for e in app.markdown]
             + [e.proto.body for e in app.get("html")])
    return "\n".join(str(p) for p in parts)


# ---------------------------------------------------------------- waiting list
def test_every_status_has_a_label():
    assert set(STATUS_LABELS) == set(BOOKING_STATUSES)


def test_waiting_list_entries_are_not_counted_as_bookings(portal_conn, ids, users):
    bs.create_booking(portal_conn, user_id=ids["staff"], resource_id=ids["room"], start_at=at(10), end_at=at(11))
    actions.create_user_booking(portal_conn, users["student"], resource_id=ids["room"],
                                start_at=at(10), end_at=at(11), waitlist=True)
    summary = queries.student_activity_summary(portal_conn, ids["student"])
    assert (summary["total_made"], summary["active_bookings"], summary["hours_booked"]) == (0, 0, 0)
    assert queries.student_activity_by_resource(portal_conn, ids["student"]) == []
    assert queries.student_activity_weekly(portal_conn, ids["student"]) == []
    # ...but My bookings lists them, so they can be left
    assert [r["status"] for r in queries.student_bookings(portal_conn, ids["student"])] == ["waitlisted"]




def test_availability_page_offers_and_joins_the_waiting_list(portal_conn, ids, users):
    bs.create_booking(portal_conn, user_id=ids["staff"], resource_id=ids["room"], start_at=at(10), end_at=at(11))

    app = open_page(users["student"], "views/availability.py")
    app.date_input(key="avail_date").set_value(DAY)
    app.time_input(key="avail_start").set_value(time(10, 0))
    app.time_input(key="avail_end").set_value(time(11, 0))
    app.run()
    keys = [b.key for b in app.button]
    assert f"wait_avail_{ids['room']}" in keys        # taken: can queue
    assert f"wait_avail_{ids['lab']}" not in keys     # free: book it instead
    assert f"book_avail_{ids['lab']}" in keys

    app.button(key=f"wait_avail_{ids['room']}").click().run()
    app.text_input(key="wait_reason").input("Group revision")
    app.button(key=f"FormSubmitter:wait_form_{ids['room']}-Join waiting list").click().run()

    assert not app.exception
    assert "You are number 1 in the queue" in page_text(app)
    rows = bs.list_waitlist(portal_conn, user_id=ids["student"])
    assert [(r["resource_id"], r["reason"]) for r in rows] == [(ids["room"], "Group revision")]


def test_my_bookings_shows_queue_position_and_pending_note(portal_conn, ids, users, camera):
    bs.create_booking(portal_conn, user_id=ids["staff"], resource_id=ids["room"], start_at=at(10), end_at=at(11))
    entry = actions.create_user_booking(portal_conn, users["student"], resource_id=ids["room"],
                                        start_at=at(10), end_at=at(11), waitlist=True)
    actions.create_user_booking(portal_conn, users["student"], resource_id=camera, start_at=at(14), end_at=at(15))

    app = open_page(users["student"], "views/my_bookings.py")
    text = page_text(app)
    assert not app.exception
    assert "Waitlisted · #1 in queue" in text
    assert "Waiting for admin approval" in text
    # a waiting-list entry can be left but not edited
    assert "Leave waiting list" in {b.label for b in app.button}
    assert f"edit_btn_{entry['id']}" not in {b.key for b in app.button}


# ---------------------------------------------------------------- who needs approval
def test_only_students_equipment_bookings_need_approval(portal_conn, ids, users, admin, camera):
    student_req = actions.create_user_booking(portal_conn, users["student"], resource_id=camera,
                                              start_at=at(9), end_at=at(10))
    staff_booking = actions.create_user_booking(portal_conn, users["staff"], resource_id=camera,
                                                start_at=at(11), end_at=at(12))
    admin_booking = actions.create_user_booking(portal_conn, admin, resource_id=camera,
                                                start_at=at(13), end_at=at(14))
    assert [student_req["status"], staff_booking["status"], admin_booking["status"]] == [
        "pending", "confirmed", "confirmed"]


def test_admin_booking_equipment_for_a_student_counts_as_approved(portal_conn, ids, admin, camera):
    created = actions.create_user_booking(portal_conn, admin, target_user_id=ids["student"],
                                          resource_id=camera, start_at=at(15), end_at=at(16))
    assert (created["user_id"], created["status"]) == (ids["student"], "confirmed")


# ---------------------------------------------------------------- approving
@pytest.mark.parametrize("role", ["student", "staff"])
def test_only_admins_can_approve_or_reject(portal_conn, ids, users, camera, role):
    req = actions.create_user_booking(portal_conn, users["student"], resource_id=camera,
                                      start_at=at(9), end_at=at(10))
    for action in (actions.approve_user_booking, actions.reject_user_booking):
        with pytest.raises(PermissionDeniedError, match="Only admins"):
            action(portal_conn, users[role], req["id"])
    with pytest.raises(PermissionDeniedError):
        actions.pending_approvals(portal_conn, users[role])
    assert bs.get_booking(portal_conn, req["id"])["status"] == "pending"




def test_approvals_page_is_admin_only():
    from student_portal.roles import ROLE_SPECS
    titles = {role: [t for _p, t, _d in specs] for role, specs in ROLE_SPECS.items()}
    assert "Approvals" in titles["admin"]
    assert "Approvals" not in titles["staff"] and "Approvals" not in titles["student"]


def test_admin_approves_and_rejects_on_the_approvals_page(portal_conn, ids, users, admin, camera):
    first = actions.create_user_booking(portal_conn, users["student"], resource_id=camera,
                                        start_at=at(9), end_at=at(10))
    second = actions.create_user_booking(portal_conn, users["student"], resource_id=camera,
                                         start_at=at(11), end_at=at(12))

    app = open_page(admin, "views/approvals.py")
    assert not app.exception
    assert "TEST Camera" in page_text(app)

    app.button(key=f"appr_approve_{first['id']}").click().run()
    assert f"Approved booking #{first['id']}" in page_text(app)
    assert bs.get_booking(portal_conn, first["id"])["status"] == "confirmed"

    app.button(key=f"appr_reject_{second['id']}").click().run()
    assert bs.get_booking(portal_conn, second["id"])["status"] == "pending"  # asks first
    app.button(key=f"appr_confirm_reject_{second['id']}").click().run()
    assert not app.exception
    assert bs.get_booking(portal_conn, second["id"])["status"] == "cancelled"
