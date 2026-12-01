"""Tests for the application factory (no database needed)."""
from src import create_app


def test_test_config_overrides_database_url():
    app = create_app({"TESTING": True, "DATABASE_URL": "postgresql://example/other"})
    assert app.testing
    assert app.config["DATABASE_URL"] == "postgresql://example/other"


def test_cli_commands_are_registered():
    app = create_app({"TESTING": True})
    assert {"init-db", "seed-db"} <= set(app.cli.list_commands(None))
