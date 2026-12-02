"""Analytics queries checked against the expected values in the dashboard spec.

The seed data must be generated for 2026-12-01 (python scripts/generate_seed.py
--today 2026-12-01; python -m src.cli seed-db --yes). The full default range is
5 Oct to 13 Dec 2026.
"""
from datetime import date

import pytest

from src.dashboard import analytics as a

FROM, TO = date(2026, 10, 5), date(2026, 12, 13)
EMPTY_FROM, EMPTY_TO = date(2027, 1, 1), date(2027, 1, 7)   # a week with no bookings


@pytest.fixture
def stats(conn):
    return a.resource_stats(conn, FROM, TO)


def by_name(rows, name):
    return next(r for r in rows if r["name"] == name)


# ---------------------------------------------------------------- date range
def test_default_range_is_first_to_last_booking_day(conn):
    assert a.default_range(conn) == (FROM, TO)


def test_check_range_rejects_reversed_range():
    with pytest.raises(ValueError, match="'from' date must be on or before"):
        a.check_range(TO, FROM)


@pytest.mark.parametrize("func", [
    a.headline, a.resource_stats, a.weekly_trend, a.heatmap, a.busiest_slot,
    a.course_fairness, a.bookings_export,
])
def test_every_ranged_query_rejects_reversed_range(conn, func):
    with pytest.raises(ValueError):
        func(conn, TO, FROM)


# ---------------------------------------------------------------- headline
def test_headline_figures(conn):
    h = a.headline(conn, FROM, TO)
    assert (h["bookings"], h["made"], h["cancelled"]) == (887, 1090, 203)
    assert round(h["hours"], 1) == 1656.5
    assert h["resources"] == 14
    assert round(h["cancellation_rate"], 1) == 18.6
    assert h["late_cancelled"] == 40
    assert round(h["no_show_rate"], 1) == 9.6
    assert h["users"] == 37


def test_headline_empty_range_gives_zeros_and_no_rates(conn):
    h = a.headline(conn, EMPTY_FROM, EMPTY_TO)
    assert (h["bookings"], h["made"], h["cancelled"], h["users"]) == (0, 0, 0, 0)
    assert h["hours"] == 0
    assert h["cancellation_rate"] is None and h["no_show_rate"] is None


# ---------------------------------------------------------------- per resource
def test_most_booked_top_eight(stats):
    top = [(r["name"], r["bookings"]) for r in a.most_booked(stats)]
    assert top == [
        ("Study Room A", 146), ("Study Room B", 131), ("Study Room C", 88), ("GPU Lab", 81),
        ("Collaboration Hub", 78), ("Quiet Pod 1", 71), ("Maths and Stats Support", 66),
        ("Laptop Loan Kit", 63),
    ]


def test_utilisation_rows_top_six_then_lowest_two(stats):
    rows = [(r["name"], round(r["utilisation"], 1), round(r["no_show_hours"])) for r in a.utilisation_rows(stats)]
    assert rows == [
        ("Study Room A", 31.1, 17), ("Study Room B", 27.3, 17), ("GPU Lab", 25.1, 17),
        ("Laptop Loan Kit", 20.2, 5), ("Quiet Pod 1", 15.4, 9), ("Study Room C", 15.1, 13),
        ("VR Headset Set", 1.8, 1), ("Seminar Pod B", 0.0, 0),
    ]


@pytest.mark.parametrize("name, bookings, cancelled, hours, util, no_show, avg_group, seats", [
    ("Study Room A", 146, 60, 283.0, 31.1, 7.0, 4.1, 68),
    ("Quiet Pod 1", 71, 12, 140.0, 15.4, 11.8, 1.0, 100),
    ("Computer Lab 1", 60, 10, 124.0, 13.6, 4.9, 6.3, 21),
])
def test_resource_statistics(stats, name, bookings, cancelled, hours, util, no_show, avg_group, seats):
    r = by_name(stats, name)
    assert (r["bookings"], r["cancelled"]) == (bookings, cancelled)
    assert round(r["hours"], 1) == hours
    assert round(r["utilisation"], 1) == util
    assert round(r["no_show_rate"], 1) == no_show
    assert round(r["avg_group"], 1) == avg_group
    assert round(r["seats_filled"]) == seats


def test_resource_with_no_bookings_still_appears(stats):
    r = by_name(stats, "Seminar Pod B")
    assert (r["bookings"], r["cancelled"], r["hours"], r["utilisation"]) == (0, 0, 0, 0)
    assert r["no_show_rate"] is None
    assert r["avg_group"] == 0 and r["capacity"] == 8


def test_resource_stats_empty_range_lists_every_resource(conn):
    rows = a.resource_stats(conn, EMPTY_FROM, EMPTY_TO)
    assert len(rows) == 14
    assert all(r["bookings"] == 0 and r["utilisation"] == 0 for r in rows)


def test_retired_resource_is_marked(stats):
    assert by_name(stats, "Old Media Room")["is_active"] is False


def test_button_resources_active_in_type_then_name_order(stats):
    names = [r["name"] for r in a.button_resources(stats)]
    assert len(names) == 13
    assert names[0] == "Quiet Pod 1" and names[-1] == "Seminar Pod B"
    assert "Old Media Room" not in names


def test_default_resource_is_most_booked(stats):
    assert a.default_resource(stats)["name"] == "Study Room A"


# ---------------------------------------------------------------- weekly trend
def test_weekly_trend(conn):
    weeks = a.weekly_trend(conn, FROM, TO)
    assert weeks[0]["week_start"] == date(2026, 10, 5) and weeks[-1]["week_start"] == date(2026, 12, 7)
    assert [w["bookings"] for w in weeks] == [54, 66, 72, 89, 95, 42, 98, 127, 116, 128]
    assert [w["cancelled"] for w in weeks] == [7, 16, 21, 16, 19, 13, 21, 33, 28, 29]


def test_weekly_trend_for_one_resource(conn, stats):
    weeks = a.weekly_trend(conn, FROM, TO, resource_id=by_name(stats, "Study Room A")["id"])
    assert [w["bookings"] for w in weeks] == [12, 10, 13, 15, 12, 7, 21, 22, 14, 20]


def test_weekly_trend_fills_empty_weeks_with_zero(conn):
    weeks = a.weekly_trend(conn, EMPTY_FROM, EMPTY_TO)   # Fri 1 Jan to Thu 7 Jan
    assert [(w["week_start"], w["bookings"], w["cancelled"]) for w in weeks] == [
        (date(2026, 12, 28), 0, 0), (date(2027, 1, 4), 0, 0),
    ]


def test_reading_week_is_week_six(conn):
    assert a.reading_week_start(conn) == date(2026, 11, 9)


# ---------------------------------------------------------------- heatmap and busiest slot
def test_heatmap_grid_and_peak(conn):
    grid = a.heatmap(conn, FROM, TO)
    assert len(grid) == 7 and all(len(row) == 13 for row in grid)
    assert a.heatmap_peak(grid) == (31, "Wed", 12)
    assert sum(map(sum, grid)) == 887


def test_heatmap_empty_range_is_all_zero(conn):
    grid = a.heatmap(conn, EMPTY_FROM, EMPTY_TO)
    assert sum(map(sum, grid)) == 0
    assert a.heatmap_peak(grid) is None


@pytest.mark.parametrize("name, slot", [
    ("Study Room A", ("Tue", 12)), ("Quiet Pod 1", ("Thu", 12)),
    ("Computer Lab 1", ("Wed", 13)), ("Seminar Pod B", None),
])
def test_busiest_slot(conn, stats, name, slot):
    assert a.busiest_slot(conn, FROM, TO, resource_id=by_name(stats, name)["id"]) == slot


# ---------------------------------------------------------------- course fairness
def test_course_fairness(conn):
    rows, average = a.course_fairness(conn, FROM, TO)
    assert [(r["code"], round(r["per_student"], 1)) for r in rows] == [
        ("MSC-AAI", 35.8), ("BSC-CS", 29.8), ("BSC-DS", 27.7),
        ("MSC-CYB", 24.2), ("MSC-BA", 17.2), ("MENG-ME", 8.8),
    ]
    assert round(average, 1) == 23.9


def test_course_fairness_empty_range(conn):
    rows, average = a.course_fairness(conn, EMPTY_FROM, EMPTY_TO)
    assert all(r["bookings"] == 0 and r["per_student"] == 0 for r in rows)
    assert average == 0


# ---------------------------------------------------------------- day timeline
def test_day_timeline_study_room_a_wed_2_dec(conn, stats):
    rows = a.day_timeline(conn, by_name(stats, "Study Room A")["id"], date(2026, 12, 2))
    assert [(r["start_at"].strftime("%H:%M"), r["end_at"].strftime("%H:%M"), r["full_name"], r["status"])
            for r in rows] == [
        ("12:00", "13:00", "Quinn Evans", "confirmed"),
        ("13:00", "16:00", "Grace Green", "confirmed"),
        ("17:00", "20:00", "Chloe Okafor", "confirmed"),
    ]
    assert rows[2]["group_label"] == "MSC-AAI"


def test_day_timeline_empty_day(conn, stats):
    assert a.day_timeline(conn, by_name(stats, "Seminar Pod B")["id"], date(2026, 12, 2)) == []


# ---------------------------------------------------------------- CSV export
def test_export_has_every_row_in_range_and_no_names(conn):
    rows = a.bookings_export(conn, FROM, TO)
    assert len(rows) == 1090
    assert list(rows[0]) == ["booking ID", "resource", "resource type", "start", "end",
                             "status", "attendees", "course or role"]
    names = {r["full_name"] for r in conn.execute("SELECT full_name FROM users").fetchall()}
    assert not any(str(v) in names for row in rows for v in row.values())


# ---------------------------------------------------------------- user card
def test_user_card_has_role_and_department_name(conn):
    uid = conn.execute("SELECT id FROM users WHERE university_id = 's1000001'").fetchone()["id"]
    card = a.user_card(conn, uid)
    assert card == {"full_name": "Alex Morgan", "role": "admin", "department": "Library and Learning Resources"}


# ---------------------------------------------------------------- review fixes
def _insert_booking(conn, start, end, status="confirmed"):
    """Add a booking for Seminar Pod B (which has none) by the first student; rolled back after the test."""
    resource = conn.execute("SELECT id FROM resources WHERE name = 'Seminar Pod B'").fetchone()["id"]
    user = conn.execute("SELECT id FROM users WHERE role = 'student' ORDER BY id LIMIT 1").fetchone()["id"]
    conn.execute(
        "INSERT INTO bookings (user_id, resource_id, status, start_at, end_at) VALUES (%s, %s, %s, %s, %s)",
        (user, resource, status, start, end),
    )


def test_cancelled_rows_do_not_move_term_start_or_reading_week(conn):
    _insert_booking(conn, "2026-09-28 10:00", "2026-09-28 11:00", status="cancelled")
    assert a.default_range(conn) == (FROM, TO)
    assert a.reading_week_start(conn) == date(2026, 11, 9)


def test_heatmap_ignores_bookings_outside_opening_hours(conn):
    _insert_booking(conn, "2026-10-06 07:00", "2026-10-06 08:00")
    _insert_booking(conn, "2026-10-06 21:00", "2026-10-06 22:00")
    grid = a.heatmap(conn, FROM, TO)
    assert sum(map(sum, grid)) == 887        # neither booking lands in a cell
    assert grid[1][-1] == 0                  # nothing wrapped into Tue 20:00
