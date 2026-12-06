"""Two users booking the same slot at the same moment.

Unlike the other tests, these use several real connections, as several users
would. A booking is only visible to other connections once it is committed, so
the test resources and users here ARE committed, then deleted again when each
test finishes (even if it fails). They are all named TEST-RACE and booked in
December 2099, so they never mix with the seed data.

What is being proved: however the bookings arrive, exactly one gets the slot
and every other user gets the normal BookingClashError, never a database
error such as "deadlock detected". Bookings for one resource take turns (a
per-resource lock in booking_service), so the second waits for the first to
finish and its clash check then sees the first booking; the database's
bookings_no_clash rule stays as the safety net.
"""
import threading
import time
from datetime import datetime

import psycopg
import pytest
from psycopg.rows import dict_row

from src import config
from src.errors import BookingClashError
from src.services import booking_service as bs

DATABASE_URL = config.database_url()

NOW = datetime(2099, 11, 1, 9, 0)
START, END = datetime(2099, 12, 1, 10, 0), datetime(2099, 12, 1, 11, 0)  # a Tuesday
CODE = "TEST-RACE"


def connect():
    conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    conn.execute("SET lock_timeout = '10s'")  # never hang the test run
    conn.commit()
    return conn


def _delete_test_rows(conn):
    """Remove everything this file creates, in foreign-key order."""
    conn.execute(
        "DELETE FROM bookings WHERE resource_id IN "
        "(SELECT r.id FROM resources r JOIN departments d ON d.id = r.department_id WHERE d.code = %s)",
        (CODE,),
    )
    conn.execute("DELETE FROM resources WHERE department_id IN (SELECT id FROM departments WHERE code = %s)", (CODE,))
    conn.execute("DELETE FROM users WHERE department_id IN (SELECT id FROM departments WHERE code = %s)", (CODE,))
    conn.execute("DELETE FROM courses WHERE code = %s", (CODE,))
    conn.execute("DELETE FROM departments WHERE code = %s", (CODE,))


@pytest.fixture
def race(database_ready):
    """Commit a test room and five test students; delete them afterwards."""
    setup = psycopg.connect(DATABASE_URL, row_factory=dict_row, autocommit=True)
    _delete_test_rows(setup)  # leftovers from a run that was killed part-way

    def one(sql, params=()):
        return setup.execute(sql + " RETURNING id", params).fetchone()["id"]

    dept = one("INSERT INTO departments (code, name) VALUES (%s, 'Race Test Department')", (CODE,))
    course = one("INSERT INTO courses (code, name, department_id) VALUES (%s, 'Race Test Course', %s)", (CODE, dept))
    room = one(
        "INSERT INTO resources (name, resource_type, department_id, location, capacity) "
        "VALUES ('TEST-RACE Room', 'study_room', %s, 'Test Building', 6)",
        (dept,),
    )
    students = [
        one(
            "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id) "
            "VALUES (%s, %s, %s, 'hash', 'student', %s, %s)",
            (f"TEST-RACE-{i}", f"Race Student {i}", f"race{i}@test.invalid", dept, course),
        )
        for i in range(5)
    ]
    try:
        yield {"room": room, "students": students}
    finally:
        _delete_test_rows(setup)
        setup.close()


def book(conn, user_id, room):
    return bs.create_booking(conn, user_id=user_id, resource_id=room, start_at=START, end_at=END, now=NOW)


def run_in_thread(func):
    """Start func() in a thread; the returned dict gets 'value' or 'error'."""
    outcome = {}

    def target():
        try:
            outcome["value"] = func()
        except Exception as exc:  # handed back to the test to check
            outcome["error"] = exc

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    return thread, outcome


def wait_until_blocked(watcher, conn, timeout=10):
    """Wait until `conn` is stuck waiting for a lock held by another connection."""
    pid = conn.info.backend_pid
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = watcher.execute("SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s", (pid,)).fetchone()
        if row and row["wait_event_type"] == "Lock":
            return
        time.sleep(0.02)
    pytest.fail("The second booking never waited for the first one.")


def test_second_booking_waits_then_gets_a_friendly_clash_error(race):
    """A saves but hasn't committed; B waits; A commits; B is refused."""
    a, b = connect(), connect()
    watcher = psycopg.connect(DATABASE_URL, row_factory=dict_row, autocommit=True)
    try:
        first = book(a, race["students"][0], race["room"])  # saved, not yet committed

        # B has to wait for A (same resource) before it can check for clashes
        thread, outcome = run_in_thread(lambda: book(b, race["students"][1], race["room"]))
        wait_until_blocked(watcher, b)

        a.commit()
        thread.join(timeout=10)

        assert isinstance(outcome.get("error"), BookingClashError), outcome
        assert "already booked" in str(outcome["error"])
        assert [c["id"] for c in outcome["error"].conflicts] == [first["id"]]
        b.rollback()
        assert len(bs.list_bookings(b, resource_id=race["room"])) == 1
    finally:
        for conn in (a, b, watcher):
            conn.close()


def test_second_booking_goes_through_if_the_first_is_abandoned(race):
    """If A rolls back instead of committing, the waiting booking B succeeds."""
    a, b = connect(), connect()
    watcher = psycopg.connect(DATABASE_URL, row_factory=dict_row, autocommit=True)
    try:
        book(a, race["students"][0], race["room"])
        thread, outcome = run_in_thread(lambda: book(b, race["students"][1], race["room"]))
        wait_until_blocked(watcher, b)

        a.rollback()
        thread.join(timeout=10)

        assert "error" not in outcome, outcome
        assert outcome["value"]["user_id"] == race["students"][1]
    finally:
        for conn in (a, b, watcher):
            conn.rollback()
            conn.close()


def test_five_users_booking_at_once_only_one_wins(race):
    """Five users press "book" together; exactly one booking is saved."""
    conns = [connect() for _ in race["students"]]
    ready = threading.Barrier(len(conns))

    def attempt(conn, user_id):
        ready.wait(timeout=10)  # everyone starts at the same moment
        try:
            booking = book(conn, user_id, race["room"])
            conn.commit()
            return booking
        except BookingClashError:
            conn.rollback()
            raise

    try:
        runs = [run_in_thread(lambda c=c, u=u: attempt(c, u)) for c, u in zip(conns, race["students"])]
        for thread, _ in runs:
            thread.join(timeout=20)
        outcomes = [outcome for _, outcome in runs]

        winners = [o["value"] for o in outcomes if "value" in o]
        losers = [o["error"] for o in outcomes if "error" in o]
        assert len(winners) == 1, outcomes
        assert len(losers) == 4 and all(isinstance(e, BookingClashError) for e in losers), losers
        assert all([c["id"] for c in e.conflicts] == [winners[0]["id"]] for e in losers)

        saved = bs.list_bookings(conns[0], resource_id=race["room"])
        assert [r["id"] for r in saved] == [winners[0]["id"]]
    finally:
        for conn in conns:
            conn.rollback()
            conn.close()
