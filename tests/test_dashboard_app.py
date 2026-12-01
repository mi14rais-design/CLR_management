"""The dashboard app: not logged in, admin dashboard, and CLI fallback for other roles."""
from pathlib import Path

import psycopg
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard.messages import DB_UNAVAILABLE, NO_DASHBOARD, NOT_LOGGED_IN

APP = str(Path(__file__).parent.parent / "src" / "dashboard" / "app.py")


def run_as(monkeypatch, user):
    monkeypatch.setattr("src.dashboard.session.current_user", lambda: user)
    return AppTest.from_file(APP, default_timeout=10).run()


def test_not_logged_in_message(monkeypatch):
    at = run_as(monkeypatch, None)
    assert not at.exception
    assert at.info[0].value == NOT_LOGGED_IN


def test_admin_sees_empty_dashboard(monkeypatch):
    at = run_as(monkeypatch, {"id": 1, "role": "admin", "full_name": "Alex Morgan"})
    assert not at.exception
    assert at.title[0].value == "Admin dashboard"
    assert [i.value for i in at.info] == ["Analytics coming soon"] * 3


@pytest.mark.parametrize("role", ["staff", "student"])
def test_other_roles_fall_back_to_cli(monkeypatch, role):
    at = run_as(monkeypatch, {"id": 2, "role": role, "full_name": "Some One"})
    assert not at.exception
    assert at.info[0].value == NO_DASHBOARD.format(role=role)


def test_database_down_shows_friendly_error(monkeypatch):
    def boom():
        raise psycopg.OperationalError("connection to server at 127.0.0.1 failed")

    monkeypatch.setattr("src.dashboard.session.current_user", boom)
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert not at.exception
    assert at.error[0].value == DB_UNAVAILABLE
    assert "127.0.0.1" not in at.error[0].value
