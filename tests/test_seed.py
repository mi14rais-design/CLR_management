"""Checks that seed.sql loads cleanly and covers every feature in the brief.

seed.sql is run inside the test transaction and rolled back afterwards, so
your current data is untouched.
"""
from src.constants import BOOKING_STATUSES, RESOURCE_TYPES, ROLES

# The `seeded` fixture (seed.sql loaded inside the test transaction) is in conftest.py.


def scalar(conn, sql):
    return next(iter(conn.execute(sql).fetchone().values()))


def column(conn, sql):
    return [next(iter(r.values())) for r in conn.execute(sql).fetchall()]


def test_seed_loads_a_realistic_volume(seeded):
    assert scalar(seeded, "SELECT COUNT(*) FROM bookings") >= 800
    assert scalar(seeded, "SELECT COUNT(*) FROM users WHERE role = 'student'") >= 30


def test_every_role_type_and_status_is_present(seeded):
    assert set(column(seeded, "SELECT DISTINCT role::text FROM users")) == set(ROLES)
    assert set(column(seeded, "SELECT DISTINCT resource_type::text FROM resources")) == set(RESOURCE_TYPES)
    assert set(column(seeded, "SELECT DISTINCT status::text FROM bookings")) == set(BOOKING_STATUSES)


def test_every_course_has_bookings_for_fairness_analysis(seeded):
    courses_without = scalar(
        seeded,
        "SELECT COUNT(*) FROM courses c WHERE NOT EXISTS ("
        "  SELECT 1 FROM bookings b JOIN users u ON u.id = b.user_id WHERE u.course_id = c.id)",
    )
    assert courses_without == 0


def test_there_is_an_unused_resource(seeded):
    unused = column(
        seeded,
        "SELECT r.name FROM resources r LEFT JOIN bookings b ON b.resource_id = r.id "
        "WHERE r.is_active GROUP BY r.id HAVING COUNT(b.id) = 0",
    )
    assert unused, "expected at least one active resource with no bookings"


def test_inactive_resource_and_user_keep_their_history(seeded):
    assert scalar(
        seeded,
        "SELECT COUNT(*) FROM bookings b JOIN resources r ON r.id = b.resource_id WHERE NOT r.is_active",
    ) > 0
    assert scalar(
        seeded,
        "SELECT COUNT(*) FROM bookings b JOIN users u ON u.id = b.user_id WHERE NOT u.enrolled",
    ) > 0


def test_bookings_span_the_whole_term(seeded):
    weeks = scalar(seeded, "SELECT COUNT(DISTINCT date_trunc('week', start_at)) FROM bookings")
    assert weeks >= 10


def test_midweek_is_busier_than_weekend(seeded):
    rows = seeded.execute(
        "SELECT EXTRACT(ISODOW FROM start_at) AS dow, COUNT(*) AS n FROM bookings "
        "WHERE status <> 'cancelled' GROUP BY 1"
    ).fetchall()
    by_day = {int(r["dow"]): r["n"] for r in rows}
    assert by_day[3] > by_day[6] and by_day[3] > by_day[7]  # Wed vs Sat, Sun


def test_every_waiting_list_entry_is_queued_behind_a_live_booking(seeded):
    """Demo waiting lists: each entry waits for a slot someone else holds."""
    assert scalar(seeded, "SELECT COUNT(*) FROM bookings WHERE status = 'waitlisted'") > 0
    assert scalar(
        seeded,
        "SELECT COUNT(*) FROM bookings w WHERE w.status = 'waitlisted' AND NOT EXISTS ("
        "  SELECT 1 FROM bookings l WHERE l.resource_id = w.resource_id AND l.user_id <> w.user_id"
        "  AND l.status IN ('pending', 'confirmed')"
        "  AND l.start_at < w.end_at AND w.start_at < l.end_at)",
    ) == 0


def test_demo_statuses_follow_the_approval_rule(seeded):
    """Pending = waiting for an admin, which only students' equipment bookings do;
    and no student equipment booking is confirmed without an admin approving it."""
    rows = seeded.execute(
        "SELECT r.resource_type = 'equipment' AND u.role = 'student' AS needs_approval, "
        "       b.status::text AS status, COUNT(*) AS n "
        "FROM bookings b JOIN resources r ON r.id = b.resource_id JOIN users u ON u.id = b.user_id "
        "WHERE b.status IN ('pending', 'confirmed') GROUP BY 1, 2"
    ).fetchall()
    counts = {(r["needs_approval"], r["status"]): r["n"] for r in rows}
    assert counts.get((True, "pending"), 0) > 0          # something for the Approvals page
    assert counts.get((True, "confirmed"), 0) == 0
    assert counts.get((False, "pending"), 0) == 0
    assert counts.get((False, "confirmed"), 0) > 0


def test_a_cancelled_booking_overlaps_a_live_one(seeded):
    """Demo case: cancelled bookings never block a slot."""
    assert scalar(
        seeded,
        "SELECT COUNT(*) FROM bookings c JOIN bookings l "
        "ON c.resource_id = l.resource_id AND c.id <> l.id "
        "AND c.status = 'cancelled' AND l.status <> 'cancelled' "
        "AND c.start_at < l.end_at AND l.start_at < c.end_at",
    ) > 0
