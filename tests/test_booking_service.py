"""Tests for src/services/booking_service.py (written before the service).

Covers the booking CRUD, the business rules (opening hours, length, capacity,
enrolled users, active resources), clash detection with friendly errors, and
the availability search students use to find free spaces.

All test data is in December 2099 on TEST resources and is rolled back.
"""
from datetime import date, datetime

import pytest
from psycopg import errors as pg_errors

from src.errors import BookingClashError, NotFoundError, ValidationError
from src.services import booking_service as bs

NOW = datetime(2099, 11, 1, 9, 0)  # "current time" for every test
TUE = date(2099, 12, 1)  # a Tuesday


def at(hour, minute=0, day=TUE):
    return datetime(day.year, day.month, day.day, hour, minute)


@pytest.fixture
def book(conn, ids):
    """Create a booking through the service with sensible defaults."""

    def _book(start=10, end=11, **kw):
        kw.setdefault("user_id", ids["student"])
        kw.setdefault("resource_id", ids["room"])
        start_at = start if isinstance(start, datetime) else at(start)
        end_at = end if isinstance(end, datetime) else at(end)
        return bs.create_booking(conn, start_at=start_at, end_at=end_at, now=NOW, **kw)

    return _book


# ---------------------------------------------------------------- create
def test_create_booking_returns_the_new_row(book, ids):
    b = book(10, 12, reason="Group project", attendees=4)
    assert b["id"] > 0
    assert b["status"] == "confirmed"
    assert b["resource_id"] == ids["room"]
    assert b["start_at"] == at(10) and b["end_at"] == at(12)
    assert b["reason"] == "Group project"
    assert b["attendees"] == 4


def test_create_booking_can_be_pending(book):
    assert book(status="pending")["status"] == "pending"


def test_reason_is_trimmed_and_blank_becomes_none(book):
    assert book(10, 11, reason="  Revision  ")["reason"] == "Revision"
    assert book(11, 12, reason="   ")["reason"] is None


@pytest.mark.parametrize(
    "start, end, message",
    [
        (11, 10, "end time must be after the start time"),
        (10, 10, "end time must be after the start time"),
        (7, 9, "between 08:00 and 21:00"),
        (20, 22, "between 08:00 and 21:00"),
        (9, 14, "at most 4 hours"),
    ],
)
def test_invalid_times_are_rejected(book, start, end, message):
    with pytest.raises(ValidationError, match=message):
        book(start, end)


def test_booking_cannot_span_two_days(book):
    with pytest.raises(ValidationError, match="same day"):
        book(at(20), at(9, day=date(2099, 12, 2)))


def test_booking_cannot_start_in_the_past(conn, ids):
    with pytest.raises(ValidationError, match="past"):
        bs.create_booking(
            conn, user_id=ids["student"], resource_id=ids["room"],
            start_at=at(10), end_at=at(11), now=at(10, 30),
        )


def test_attendees_must_fit_capacity(book):
    with pytest.raises(ValidationError, match="holds at most 6"):
        book(attendees=7)


def test_attendees_must_be_at_least_one(book):
    with pytest.raises(ValidationError, match="at least 1"):
        book(attendees=0)


def test_reason_too_long_is_rejected(book):
    with pytest.raises(ValidationError, match="255"):
        book(reason="x" * 256)


def test_invalid_status_is_rejected(book):
    with pytest.raises(ValidationError, match="status"):
        book(status="cancelled")  # new bookings are pending or confirmed only


def test_unknown_resource_or_user_raises_not_found(book):
    with pytest.raises(NotFoundError, match="Resource"):
        book(resource_id=-1)
    with pytest.raises(NotFoundError, match="User"):
        book(user_id=-1)


def test_retired_resource_cannot_be_booked(conn, ids, book):
    conn.execute("UPDATE resources SET is_active = FALSE WHERE id = %s", (ids["room"],))
    with pytest.raises(ValidationError, match="no longer available"):
        book()


def test_unenrolled_user_cannot_book(conn, ids, book):
    conn.execute("UPDATE users SET enrolled = FALSE WHERE id = %s", (ids["student"],))
    with pytest.raises(ValidationError, match="not enrolled"):
        book()


# ---------------------------------------------------------------- clashes
def test_clash_raises_friendly_error_listing_the_conflict(book):
    first = book(10, 12)
    with pytest.raises(BookingClashError) as excinfo:
        book(11, 13)
    err = excinfo.value
    assert "already booked" in str(err)
    assert [c["id"] for c in err.conflicts] == [first["id"]]


def test_back_to_back_bookings_are_fine(book):
    book(10, 11)
    assert book(11, 12)["id"] > 0


def test_cancelled_booking_frees_the_slot(conn, book):
    first = book(10, 11)
    bs.cancel_booking(conn, first["id"])
    assert book(10, 11)["id"] > 0


def test_find_clashes_ignores_the_booking_being_edited(conn, book, ids):
    b = book(10, 12)
    assert bs.find_clashes(conn, ids["room"], at(10), at(12)) != []
    assert bs.find_clashes(conn, ids["room"], at(10), at(12), exclude_id=b["id"]) == []


def test_database_clash_is_translated_and_connection_stays_usable(conn, book, ids):
    """Simulates a race: the clash is only caught by the database constraint."""
    first = book(10, 11)
    with pytest.raises(BookingClashError) as excinfo:
        bs._write(
            conn,
            "INSERT INTO bookings (user_id, resource_id, start_at, end_at) "
            "VALUES (%s, %s, %s, %s) RETURNING *",
            (ids["student"], ids["room"], at(10), at(11)),
            ids["room"], at(10), at(11),
        )
    assert [c["id"] for c in excinfo.value.conflicts] == [first["id"]]
    assert bs.get_booking(conn, first["id"])["id"] == first["id"]  # still usable


class DeadlockingConnection:
    """Wraps the test connection; the first `times` INSERTs fail with the error
    PostgreSQL raises when it cancels one side of a deadlock."""

    def __init__(self, conn, times):
        self.conn, self.times = conn, times

    def execute(self, sql, *args):
        if self.times and sql.lstrip().upper().startswith("INSERT"):
            self.times -= 1
            raise pg_errors.DeadlockDetected("deadlock detected")
        return self.conn.execute(sql, *args)


def test_booking_cancelled_by_a_deadlock_is_retried(conn, ids):
    """Two overlapping bookings saved at the same instant can deadlock; the one
    PostgreSQL cancels is tried again instead of failing with a raw error."""
    b = bs.create_booking(DeadlockingConnection(conn, times=2), user_id=ids["student"],
                          resource_id=ids["room"], start_at=at(10), end_at=at(11), now=NOW)
    assert bs.get_booking(conn, b["id"])["status"] == "confirmed"


def test_repeated_deadlocks_ask_the_user_to_try_again(conn, ids):
    with pytest.raises(ValidationError, match="Please try again"):
        bs.create_booking(DeadlockingConnection(conn, times=bs.MAX_WRITE_ATTEMPTS), user_id=ids["student"],
                          resource_id=ids["room"], start_at=at(10), end_at=at(11), now=NOW)
    assert bs.find_clashes(conn, ids["room"], at(10), at(11)) == []   # nothing was saved
    assert bs.get_booking(conn, bs.create_booking(conn, user_id=ids["student"], resource_id=ids["room"],
                                                  start_at=at(10), end_at=at(11), now=NOW)["id"])  # still usable


# ---------------------------------------------------------------- read
def test_get_booking_includes_resource_and_user_details(conn, book):
    b = book(reason="Revision")
    got = bs.get_booking(conn, b["id"])
    assert got["resource_name"] == "TEST Study Room"
    assert got["resource_type"] == "study_room"
    assert got["user_name"] == "Test Student"
    assert got["course_code"] == "TEST-C"


def test_get_missing_booking_raises_not_found(conn):
    with pytest.raises(NotFoundError):
        bs.get_booking(conn, -1)


def test_list_bookings_filters(conn, book, ids):
    a = book(10, 11)
    b = book(12, 13, resource_id=ids["lab"])
    c = book(14, 15)
    bs.cancel_booking(conn, c["id"])

    by_resource = bs.list_bookings(conn, resource_id=ids["room"])
    assert [x["id"] for x in by_resource] == [c["id"], a["id"]]  # newest first

    confirmed_mine = bs.list_bookings(conn, user_id=ids["student"], status="confirmed")
    assert {x["id"] for x in confirmed_mine} == {a["id"], b["id"]}

    in_range = bs.list_bookings(conn, user_id=ids["student"], date_from=TUE, date_to=TUE)
    assert len(in_range) == 3
    assert bs.list_bookings(conn, user_id=ids["student"], date_from=date(2099, 12, 2)) == []


# ---------------------------------------------------------------- update
def test_update_booking_moves_it(conn, book):
    b = book(10, 11)
    updated = bs.update_booking(conn, b["id"], start_at=at(15), end_at=at(16), now=NOW)
    assert updated["start_at"] == at(15) and updated["end_at"] == at(16)


def test_update_changes_attendees_only(conn, book):
    b = book(10, 11, reason="Old", attendees=2)
    updated = bs.update_booking(conn, b["id"], attendees=5, now=NOW)
    assert updated["attendees"] == 5
    assert (updated["start_at"], updated["end_at"], updated["reason"]) == (at(10), at(11), "Old")


@pytest.mark.parametrize("attendees, message", [(7, "holds at most 6"), (0, "at least 1")])
def test_update_attendees_must_fit_capacity(conn, book, attendees, message):
    b = book(attendees=2)
    with pytest.raises(ValidationError, match=message):
        bs.update_booking(conn, b["id"], attendees=attendees, now=NOW)
    assert bs.get_booking(conn, b["id"])["attendees"] == 2


def test_update_up_to_full_capacity_is_allowed(conn, book):
    b = book(attendees=2)
    assert bs.update_booking(conn, b["id"], attendees=6, now=NOW)["attendees"] == 6


@pytest.mark.parametrize("field, value", [("resource_id", 1), ("reason", "New"), ("user_id", 1)])
def test_update_cannot_change_other_fields(conn, book, field, value):
    b = book()
    with pytest.raises(TypeError):
        bs.update_booking(conn, b["id"], now=NOW, **{field: value})


def test_update_with_nothing_to_change_is_rejected(conn, book):
    b = book()
    with pytest.raises(ValidationError, match="Nothing to change"):
        bs.update_booking(conn, b["id"], now=NOW)


def test_update_onto_another_booking_raises_clash(conn, book):
    book(10, 11)
    b = book(12, 13)
    with pytest.raises(BookingClashError):
        bs.update_booking(conn, b["id"], start_at=at(10), end_at=at(11), now=NOW)


def test_update_extending_own_booking_is_allowed(conn, book):
    b = book(10, 11)
    assert bs.update_booking(conn, b["id"], end_at=at(12), now=NOW)["end_at"] == at(12)


def test_cancelled_booking_cannot_be_updated(conn, book):
    b = book()
    bs.cancel_booking(conn, b["id"])
    with pytest.raises(ValidationError, match="cancelled"):
        bs.update_booking(conn, b["id"], attendees=2, now=NOW)


# ---------------------------------------------------------------- status changes
def test_cancel_booking(conn, book):
    b = book()
    assert bs.cancel_booking(conn, b["id"])["status"] == "cancelled"


def test_cannot_cancel_twice(conn, book):
    b = book()
    bs.cancel_booking(conn, b["id"])
    with pytest.raises(ValidationError, match="already cancelled"):
        bs.cancel_booking(conn, b["id"])


def test_staff_can_mark_completed_or_no_show(conn, book):
    a, b = book(10, 11), book(11, 12)
    assert bs.set_status(conn, a["id"], "completed")["status"] == "completed"
    assert bs.set_status(conn, b["id"], "no_show")["status"] == "no_show"


def test_set_status_rejects_unknown_status(conn, book):
    with pytest.raises(ValidationError, match="status"):
        bs.set_status(conn, book()["id"], "lost")


# ---------------------------------------------------------------- delete
def test_delete_booking(conn, book):
    b = book()
    bs.delete_booking(conn, b["id"])
    with pytest.raises(NotFoundError):
        bs.get_booking(conn, b["id"])


def test_delete_missing_booking_raises_not_found(conn):
    with pytest.raises(NotFoundError):
        bs.delete_booking(conn, -1)


# ---------------------------------------------------------------- availability
def test_find_available_resources(conn, book, ids):
    book(10, 12)  # room taken 10-12; lab free
    free = bs.find_available_resources(conn, at(10), at(11))
    names = {r["name"] for r in free}
    assert "TEST Lab" in names and "TEST Study Room" not in names

    later = {r["name"] for r in bs.find_available_resources(conn, at(12), at(13))}
    assert "TEST Study Room" in later


def test_find_available_resources_filters_type_and_capacity(conn, ids):
    free = bs.find_available_resources(
        conn, at(10), at(11), resource_type="computer_lab", min_capacity=25
    )
    names = {r["name"] for r in free}
    assert "TEST Lab" in names
    assert all(r["resource_type"] == "computer_lab" and r["capacity"] >= 25 for r in free)


def test_free_slots_for_a_day(conn, book, ids):
    book(10, 12)
    book(14, 15)
    slots = bs.free_slots(conn, ids["room"], TUE)
    assert slots == [(at(8), at(10)), (at(12), at(14)), (at(15), at(21))]


def test_free_slots_whole_day_when_empty(conn, ids):
    assert bs.free_slots(conn, ids["lab"], TUE) == [(at(8), at(21))]
