"""BookMySpace: staff and admins get a sidebar link to the analytics dashboard.

The dashboard is a separate app (its own login), so the link is external and
opens in a new tab. Its address comes from ANALYTICS_URL in .env.
"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src import config

APP = str(Path(__file__).parent.parent / "student_portal" / "app.py")


def analytics_links(role, monkeypatch, url=None):
    if url:
        monkeypatch.setenv("ANALYTICS_URL", url)
    app = AppTest.from_file(APP, default_timeout=30)
    app.session_state["user"] = {"id": 1, "role": role, "full_name": "Test User"}
    app.run()
    assert not app.exception
    return [(link.proto.label, link.proto.page, link.proto.external)
            for link in app.get("page_link") if link.proto.label == "Analytics dashboard"]


@pytest.mark.parametrize("role", ["staff", "admin"])
def test_staff_and_admin_get_the_dashboard_link(database_ready, monkeypatch, role):
    links = analytics_links(role, monkeypatch, url="http://localhost:8502")
    assert links == [("Analytics dashboard", "http://localhost:8502", True)]


def test_students_do_not_get_the_dashboard_link(database_ready, monkeypatch):
    assert analytics_links("student", monkeypatch) == []


def test_dashboard_address_comes_from_env(database_ready, monkeypatch):
    links = analytics_links("admin", monkeypatch, url="https://analytics.example.test")
    assert links == [("Analytics dashboard", "https://analytics.example.test", True)]


def test_default_dashboard_address(monkeypatch):
    monkeypatch.setattr(config, "load_env", lambda: None)  # ignore any local .env
    monkeypatch.delenv("ANALYTICS_URL", raising=False)
    assert config.analytics_url() == "http://localhost:8502"
