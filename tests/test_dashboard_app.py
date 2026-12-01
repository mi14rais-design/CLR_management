"""The dashboard app end to end: login, access rule, both pages, logout.

Uses the seeded demo accounts (password Demo@2026) and only reads the database.
"""
from pathlib import Path

import psycopg
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard.constants import BAD_LOGIN, BAD_RANGE, DB_UNAVAILABLE, STUDENT_REFUSED

APP = str(Path(__file__).parent.parent / "src" / "dashboard" / "app.py")
ADMIN, STAFF, STUDENT = "s1000001", "jordan.ellis@uni.example.ac.uk", "u2600001"


def start():
    return AppTest.from_file(APP, default_timeout=30).run()


def login(at, user, password="Demo@2026"):
    at.text_input(key="login_id").input(user)
    at.text_input(key="login_password").input(password)
    at.button(key="FormSubmitter:login-Log in").click()
    return at.run()


def page_text(at):
    """All text on the page, including the HTML blocks the charts are drawn with."""
    parts = [e.value for e in at.markdown] + [e.value for e in at.title] + [e.value for e in at.caption]
    parts += [e.proto.body for e in at.get("html")]
    return "\n".join(str(p) for p in parts)


def test_logged_out_shows_login_form():
    at = start()
    assert not at.exception
    assert at.text_input(key="login_id") and at.text_input(key="login_password")


@pytest.mark.parametrize("user", [ADMIN, STAFF])
def test_staff_and_admin_land_on_overview(database_ready, user):
    at = login(start(), user)
    assert not at.exception
    assert at.title[0].value == "Resource usage overview"
    text = page_text(at)
    assert "Term 1, 5 Oct to 13 Dec 2026" in text
    assert "1,090 made, 203 cancelled" in text and "1,656.5" in text and "18.6%" in text


def test_student_sees_only_the_refusal(database_ready):
    at = login(start(), STUDENT)
    assert not at.exception
    assert [m.value for m in at.markdown] == [STUDENT_REFUSED]
    assert "user" not in at.session_state


def test_wrong_password_gives_shared_error(database_ready):
    at = login(start(), STAFF, "wrong")
    assert at.error[0].value == BAD_LOGIN
    assert "user" not in at.session_state


def test_unknown_user_gives_shared_error(database_ready):
    at = login(start(), "nobody@nowhere", "Demo@2026")
    assert at.error[0].value == BAD_LOGIN


def test_reversed_range_shows_error_instead_of_page(database_ready):
    at = login(start(), STAFF)
    at.date_input(key="date_from").set_value(at.date_input(key="date_to").value).run()
    at.date_input(key="date_to").set_value(at.date_input(key="date_from").value.replace(day=1)).run()
    assert at.error[0].value == BAD_RANGE
    assert not at.get("html") or "Most booked resources" not in page_text(at)


def test_resources_page_defaults_to_study_room_a(database_ready):
    at = login(start(), STAFF)
    at.switch_page("views/resources.py").run()
    assert not at.exception
    assert at.title[0].value == "Resources"
    text = page_text(at)
    assert '<div class="clr-res-name">Study Room A</div>' in text
    assert "Bookings</div><div class=\"clr-card-value\" style=\"font-size:26px\">146<" in text
    assert "4.1 / 6" in text and "68% of seats" in text and "Tue 12:00" in text


def test_logout_returns_to_login(database_ready):
    at = login(start(), ADMIN)
    at.sidebar.button(key="logout").click().run()
    assert "user" not in at.session_state
    assert at.text_input(key="login_id")


def test_database_down_shows_friendly_error(monkeypatch):
    def boom(*args, **kwargs):
        raise psycopg.OperationalError("connection to server at 127.0.0.1 failed")

    monkeypatch.setattr("src.dashboard.db.connect", boom)
    at = login(start(), ADMIN)
    assert not at.exception
    assert at.error[0].value == DB_UNAVAILABLE
