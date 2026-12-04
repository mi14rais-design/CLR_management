"""Tests for Piece 4: Admin-only Students tab (respecting auth_service rules).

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


def _future_day(offset_days=6):
    return date.today() + timedelta(days=offset_days)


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


def test_students_page_is_registered_for_admin_only():
    from student_portal.roles import ROLE_PAGES

    assert "Students" not in [p.title for p in ROLE_PAGES["student"]]
    assert "Students" not in [p.title for p in ROLE_PAGES["staff"]]
    assert "Students" in [p.title for p in ROLE_PAGES["admin"]]


@pytest.mark.parametrize("role", ["student", "staff"])
def test_search_students_blocks_non_admins_via_auth_service(portal_conn, ids, role):
    from student_portal import queries

    user = {"id": ids["staff"] if role == "staff" else ids["student"], "role": role}
    with pytest.raises(PermissionDeniedError, match="Only admins"):
        queries.search_students(portal_conn, user)


def test_search_students_returns_and_filters_students_for_admin(portal_conn, ids):
    from student_portal import queries

    admin_id = portal_conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id) "
        "VALUES ('TEST-A1', 'Test Admin', 'test.admin@test.invalid', 'hash', 'admin', %s) RETURNING id",
        (ids["dept"],),
    ).fetchone()["id"]
    admin_user = {"id": admin_id, "role": "admin", "full_name": "Test Admin"}

    all_students = queries.search_students(portal_conn, admin_user)
    assert any(s["university_id"] == "TEST-U1" for s in all_students)
    assert all(s["role"] == "student" for s in all_students)

    filtered = queries.search_students(portal_conn, admin_user, search="TEST-U1")
    assert [s["university_id"] for s in filtered] == ["TEST-U1"]


def test_staff_cannot_change_or_cancel_students_booking(portal_conn, ids):
    from student_portal.actions import cancel_user_booking, update_user_booking

    day = _future_day(5)
    b = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(11, 0)),
    )
    staff_user = {"id": ids["staff"], "role": "staff", "full_name": "Test Staff"}

    with pytest.raises(PermissionDeniedError, match="your own"):
        update_user_booking(
            portal_conn,
            staff_user,
            b["id"],
            start_at=datetime.combine(day, time(11, 0)),
            end_at=datetime.combine(day, time(12, 0)),
            attendees=1,
        )
    with pytest.raises(PermissionDeniedError, match="your own"):
        cancel_user_booking(portal_conn, staff_user, b["id"])


def test_admin_can_view_create_reschedule_and_cancel_student_booking(portal_conn, ids):
    admin_id = portal_conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id) "
        "VALUES ('TEST-A2', 'Admin Two', 'admin.two@test.invalid', 'hash', 'admin', %s) RETURNING id",
        (ids["dept"],),
    ).fetchone()["id"]

    day = _future_day(6)
    existing = bs.create_booking(
        portal_conn,
        user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(11, 0)),
        reason="Student initial slot",
    )

    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["user"] = {"id": admin_id, "role": "admin", "full_name": "Admin Two"}
    at.run()
    at.switch_page("views/students.py").run()
    assert not at.exception

    at.text_input(key="stu_search").input("TEST-U1").run()
    at.selectbox(key="stu_select").set_value(ids["student"]).run()
    assert "Student initial slot" in _all_text(at)

    # Reschedule the student's booking to 14:00-15:00
    at.button(key=f"adm_edit_btn_{existing['id']}").click().run()
    assert "Resource and reason cannot be changed" in _all_text(at)
    at.time_input(key="adm_edit_start").set_value(time(14, 0))
    at.time_input(key="adm_edit_end").set_value(time(15, 0))
    at.button(key=f"FormSubmitter:adm_edit_form_{existing['id']}-Save changes").click().run()
    assert not at.exception
    assert bs.get_booking(portal_conn, existing["id"])["start_at"] == datetime.combine(day, time(14, 0))

    # Cancel with confirmation
    at.button(key=f"adm_cancel_btn_{existing['id']}").click().run()
    assert bs.get_booking(portal_conn, existing["id"])["status"] == "confirmed"
    at.button(key=f"adm_confirm_cancel_{existing['id']}").click().run()
    assert bs.get_booking(portal_conn, existing["id"])["status"] == "cancelled"


def test_admin_book_on_behalf_detects_clash(portal_conn, ids):
    from student_portal.actions import create_user_booking

    admin_id = portal_conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id) "
        "VALUES ('TEST-A3', 'Admin Three', 'admin.three@test.invalid', 'hash', 'admin', %s) RETURNING id",
        (ids["dept"],),
    ).fetchone()["id"]
    admin_user = {"id": admin_id, "role": "admin", "full_name": "Admin Three"}
    day = _future_day(7)

    create_user_booking(
        portal_conn,
        admin_user,
        target_user_id=ids["student"],
        resource_id=ids["room"],
        start_at=datetime.combine(day, time(10, 0)),
        end_at=datetime.combine(day, time(11, 0)),
    )
    with pytest.raises(BookingClashError, match="already booked"):
        create_user_booking(
            portal_conn,
            admin_user,
            target_user_id=ids["student"],
            resource_id=ids["room"],
            start_at=datetime.combine(day, time(10, 30)),
            end_at=datetime.combine(day, time(11, 30)),
        )
