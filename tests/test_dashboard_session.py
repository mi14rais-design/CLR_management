"""current_user(): who the dashboard thinks is logged in (reads the signed CLI session)."""
import json

import pytest

from src import cli
from src.dashboard import session


@pytest.fixture
def session_file(monkeypatch, tmp_path):
    path = tmp_path / "cli_session.json"
    monkeypatch.setattr(cli, "SESSION_FILE", path)
    return path


def _user_id(conn, university_id):
    return conn.execute("SELECT id FROM users WHERE university_id = %s", (university_id,)).fetchone()["id"]


def test_no_session_returns_none(database_ready, session_file):
    assert session.current_user() is None


def test_valid_admin_session_returns_user(database_ready, session_file, conn):
    cli.save_session(_user_id(conn, "s1000001"))
    user = session.current_user()
    assert user["role"] == "admin"
    assert "password_hash" not in user


def test_expired_session_returns_none(database_ready, session_file, conn):
    uid = _user_id(conn, "s1000001")
    expires = "2000-01-01T00:00:00"  # correctly signed, so only the expiry check can reject it
    session_file.write_text(json.dumps({"user_id": uid, "expires": expires, "sig": cli._sign(f"{uid}|{expires}")}))
    assert session.current_user() is None
    assert not session_file.exists()  # the CLI's expiry branch clears the file


def test_tampered_session_returns_none(database_ready, session_file, conn):
    cli.save_session(_user_id(conn, "u2600001"))
    data = json.loads(session_file.read_text())
    data["user_id"] = _user_id(conn, "s1000001")  # student edits the file to become admin
    session_file.write_text(json.dumps(data))
    assert session.current_user() is None


def test_session_for_missing_user_returns_none(database_ready, session_file):
    cli.save_session(999999)
    assert session.current_user() is None
