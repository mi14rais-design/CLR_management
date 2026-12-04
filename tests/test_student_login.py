"""End-to-end tests for the CLR Student Portal login page and role-based routing.

Written before the login implementation (TDD). Uses the seeded demo accounts
(password Demo@2026) against PostgreSQL via Streamlit's AppTest runner.
"""
from pathlib import Path

import psycopg
import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent.parent / "student_portal" / "app.py")
ADMIN_ID = "s1000001"
STAFF_ID = "s1000002"
STUDENT_ID = "u2600001"
STUDENT_EMAIL = "aisha.ahmed.1@student.example.ac.uk"

EXPECTED_BAD_LOGIN = "Invalid university ID/email or password."
EXPECTED_EMPTY_LOGIN = "Please enter both your university ID/email and password."
EXPECTED_DB_ERROR = (
    "Cannot reach the database. Check that PostgreSQL is running and DATABASE_URL in .env is correct."
)


def start():
    """Boot the student portal app in AppTest."""
    return AppTest.from_file(APP, default_timeout=30).run()


def submit_login(at, login_id, password):
    """Fill and submit the login form."""
    at.text_input(key="login_id").input(login_id)
    at.text_input(key="login_password").input(password)
    at.button(key="FormSubmitter:login-Log in").click()
    return at.run()


def test_logged_out_shows_login_form():
    at = start()
    assert not at.exception
    assert at.text_input(key="login_id")
    assert at.text_input(key="login_password")
    assert "user" not in at.session_state


@pytest.mark.parametrize(
    "login_id, password",
    [
        ("", "Demo@2026"),
        ("   ", "Demo@2026"),
        (STUDENT_ID, ""),
        ("", ""),
    ],
)
def test_empty_credentials_show_inline_validation(login_id, password):
    at = submit_login(start(), login_id, password)
    assert not at.exception
    assert at.error[0].value == EXPECTED_EMPTY_LOGIN
    assert "user" not in at.session_state


@pytest.mark.parametrize(
    "login_id, expected_role, expected_name",
    [
        (STUDENT_ID, "student", "Aisha Ahmed"),
        (STUDENT_EMAIL, "student", "Aisha Ahmed"),
        (STAFF_ID, "staff", "Jordan Ellis"),
        (ADMIN_ID, "admin", "Alex Morgan"),
    ],
)
def test_valid_login_sets_session_and_routes_by_role(
    database_ready, login_id, expected_role, expected_name
):
    at = submit_login(start(), login_id, "Demo@2026")
    assert not at.exception
    assert "user" in at.session_state
    user = at.session_state["user"]
    assert user["role"] == expected_role
    assert user["full_name"] == expected_name
    assert "password_hash" not in user


def test_wrong_password_shows_uniform_error(database_ready):
    at = submit_login(start(), STUDENT_ID, "WrongPassword123")
    assert not at.exception
    assert at.error[0].value == EXPECTED_BAD_LOGIN
    assert "user" not in at.session_state


def test_unknown_user_shows_uniform_error(database_ready):
    at = submit_login(start(), "nobody@unknown.invalid", "Demo@2026")
    assert not at.exception
    assert at.error[0].value == EXPECTED_BAD_LOGIN
    assert "user" not in at.session_state


def test_role_routing_defines_pages_for_each_valid_role():
    from student_portal.roles import ROLE_PAGES, admin, staff, student

    assert set(ROLE_PAGES) == {"student", "staff", "admin"}
    assert ROLE_PAGES["student"] is student.PAGES
    assert ROLE_PAGES["staff"] is staff.PAGES
    assert ROLE_PAGES["admin"] is admin.PAGES
    assert all(len(pages) >= 1 for pages in ROLE_PAGES.values())
    assert ROLE_PAGES.get("guest", []) == []


def test_role_landing_shows_role_specific_permissions(database_ready):
    student_at = submit_login(start(), STUDENT_ID, "Demo@2026")
    student_text = "\n".join(
        [e.value for e in student_at.markdown]
        + [e.value for e in student_at.title]
        + [e.proto.body for e in student_at.get("html")]
    )
    assert "Aisha Ahmed" in student_text
    assert "Own bookings only" in student_text
    assert "Enrolled" in student_text
    assert "Admin tools" not in student_text

    staff_at = submit_login(start(), STAFF_ID, "Demo@2026")
    staff_text = "\n".join(
        [e.value for e in staff_at.markdown]
        + [e.value for e in staff_at.title]
        + [e.proto.body for e in staff_at.get("html")]
    )
    assert "Jordan Ellis" in staff_text
    assert "Active account" in staff_text
    assert "Enrolled" not in staff_text

    admin_at = submit_login(start(), ADMIN_ID, "Demo@2026")
    admin_text = "\n".join(
        [e.value for e in admin_at.markdown]
        + [e.value for e in admin_at.title]
        + [e.proto.body for e in admin_at.get("html")]
    )
    assert "Alex Morgan" in admin_text
    assert "Active account" in admin_text
    assert "Enrolled" not in admin_text
    assert "Admin tools" in admin_text


def test_logout_clears_session_and_returns_to_login(database_ready):
    at = submit_login(start(), STUDENT_ID, "Demo@2026")
    assert "user" in at.session_state
    at.sidebar.button(key="logout").click().run()
    assert not at.exception
    assert "user" not in at.session_state
    assert at.text_input(key="login_id")


def test_database_down_shows_friendly_error(monkeypatch):
    def boom(*args, **kwargs):
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr("student_portal.db.connect", boom)
    at = submit_login(start(), STUDENT_ID, "Demo@2026")
    assert not at.exception
    assert at.error[0].value == EXPECTED_DB_ERROR
    assert "user" not in at.session_state
