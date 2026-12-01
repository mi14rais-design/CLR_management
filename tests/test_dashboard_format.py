"""Number and date formatting used on the dashboard."""
from datetime import date, datetime

import pytest

from src.dashboard import format as f


@pytest.mark.parametrize("value, text", [(887, "887"), (1090, "1,090"), (0, "0")])
def test_count(value, text):
    assert f.count(value) == text


@pytest.mark.parametrize("value, text", [(18.64, "18.6%"), (31.0, "31.0%"), (0, "0.0%"), (None, "n/a")])
def test_pct(value, text):
    assert f.pct(value) == text


@pytest.mark.parametrize("value, text", [(1656.5, "1,656.5"), (283, "283.0"), (0, "0.0")])
def test_hours(value, text):
    assert f.hours(value) == text


def test_short_and_long_dates():
    assert f.short_date(date(2026, 10, 5)) == "5 Oct"
    assert f.long_date(date(2026, 12, 13)) == "13 Dec 2026"
    assert f.day_button(date(2026, 11, 30)) == "Mon 30 Nov"
    assert f.now_label(datetime(2026, 12, 1, 19, 24)) == "Tue 1 Dec, 19:24"


@pytest.mark.parametrize("value, step, result", [(31.1, 5, 35), (35.8, 10, 40), (30, 5, 30), (0, 5, 5)])
def test_round_up(value, step, result):
    assert f.round_up(value, step) == result


@pytest.mark.parametrize("peak, steps", [(128, [0, 40, 80, 120]), (7, [0, 10, 20, 30]), (0, [0, 10, 20, 30])])
def test_axis_steps(peak, steps):
    assert f.axis_steps(peak) == steps


@pytest.mark.parametrize("value, peak, step", [(0, 31, 0), (1, 31, 1), (31, 31, 6), (16, 31, 4), (5, 31, 1)])
def test_heat_step(value, peak, step):
    assert f.heat_step(value, peak) == step


def test_initials_and_people():
    assert f.initials("Jordan Ellis") == "JE"
    assert f.initials("Dr Priya Nair") == "DN"
    assert f.people(1) == "1 person" and f.people(4) == "4 people"
