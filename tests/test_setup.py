"""Setup without a web framework: settings and the init-db / seed-db commands.

No database needed: the commands are only checked up to their --yes guard.
"""
import importlib.util

import pytest

from src import cli, config


def test_database_url_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://example/other")
    assert config.database_url() == "postgresql://example/other"


def test_flask_is_not_needed():
    """Nothing in src imports Flask any more (it isn't in requirements.txt)."""
    import src.dashboard.analytics  # noqa: F401  (imports the whole service chain)
    import src.db  # noqa: F401
    assert "flask" not in {line.strip().lower() for line in open("requirements.txt")}
    if importlib.util.find_spec("flask") is None:
        return  # not installed at all: the imports above already prove it
    import sys
    assert not [m for m in sys.modules if m == "flask" or m.startswith("flask.")]


@pytest.mark.parametrize("command", ["init-db", "seed-db"])
def test_setup_commands_need_no_login(command):
    args = cli.build_parser().parse_args([command])
    assert args.needs_login is False


class NoDatabase:
    """Fails the test if a command touches the connection."""

    def __getattr__(self, name):
        raise AssertionError(f"the database was used ({name}) without --yes")


@pytest.mark.parametrize("argv, warning", [
    (["init-db", "--seed"], "deletes every table and ALL data"),
    (["seed-db"], "deletes ALL users, resources and bookings"),
])
def test_setup_commands_do_nothing_without_yes(capsys, argv, warning):
    args = cli.build_parser().parse_args(argv)
    args.func(NoDatabase(), args, None)
    out = capsys.readouterr().out
    assert warning in out and "--yes" in out
