"""Waiting list and equipment approval (booking_service).

Waiting list: a taken slot can be queued for with create_booking(waitlist=True).
Entries don't hold the slot; when it frees up the oldest entry that fits is
promoted. Approval: students' equipment bookings start as 'pending' until
an admin approves or rejects them; a booking an admin makes counts as approved.

All test data is in December 2099 on TEST resources and is rolled back.
"""
from datetime import date, datetime

import pytest

from src.errors import BookingClashError, ValidationError
from src.services import booking_service as bs

NOW = datetime(2099, 11, 1, 9, 0)
TUE = date(2099, 12, 1)


def at(hour, minute=0, day=TUE):
    return datetime(day.year, day.month, day.day, hour, minute)


@pytest.fixture
def people(conn, ids):
    """Three extra students plus the TEST student and staff from conftest."""
    def student(n):
        return conn.execute(
            "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id) "
            "VALUES (%s, %s, %s, 'hash', 'student', %s, %s) RETURNING id",
            (f"TEST-W{n}", f"Waiting Student {n}", f"wait{n}@test.invalid", ids["dept"], ids["course"]),
        ).fetchone()["id"]

    return {"owner": ids["student"], "staff": ids["staff"], "a": student(1), "b": student(2), "c": student(3)}


@pytest.fixture
def equipment(conn, ids):
    return conn.execute(
        "INSERT INTO resources (name, resource_type, department_id, location, capacity) "
        "VALUES ('TEST Camera', 'equipment', %s, 'Test Building', 1) RETURNING id",
        (ids["dept"],),
    ).fetchone()["id"]


@pytest.fixture
def book(conn, ids):
    def _book(user_id, start=10, end=11, resource_id=None, **kw):
        return bs.create_booking(
            conn, user_id=user_id, resource_id=resource_id or ids["room"],
            start_at=at(start), end_at=at(end), now=NOW, **kw,
        )
    return _book


def status_of(conn, booking_id):
    return bs.get_booking(conn, booking_id)["status"]


# ---------------------------------------------------------------- joining the queue


def test_taken_slot_joins_the_waiting_list_in_order(book, people):
    book(people["owner"])
    first = book(people["a"], waitlist=True)
    second = book(people["b"], waitlist=True)
    assert (first["status"], first["waitlist_position"]) == ("waitlisted", 1)
    assert (second["status"], second["waitlist_position"]) == ("waitlisted", 2)


def test_free_slot_with_waitlist_flag_is_a_normal_booking(book, people):
    b = book(people["a"], waitlist=True)
    assert b["status"] == "confirmed" and b["waitlist_position"] is None


def test_waiting_entries_do_not_hold_the_slot(conn, book, people, ids):
    live = book(people["owner"])
    book(people["a"], waitlist=True)
    assert [c["id"] for c in bs.find_clashes(conn, ids["room"], at(10), at(11))] == [live["id"]]
    bs.cancel_booking(conn, live["id"], now=NOW)  # promotes a; nothing else is in the way
    assert bs.free_slots(conn, ids["room"], TUE)[0] == (at(8), at(10))


def test_cannot_queue_behind_your_own_booking(book, people):
    book(people["owner"])
    with pytest.raises(ValidationError, match="already have this resource booked"):
        book(people["owner"], waitlist=True)


def test_cannot_join_the_same_queue_twice(book, people):
    book(people["owner"])
    book(people["a"], waitlist=True)
    with pytest.raises(ValidationError, match="already on the waiting list"):
        book(people["a"], 10, 11, waitlist=True)


def test_waiting_list_still_checks_the_booking_rules(book, people):
    book(people["owner"])
    with pytest.raises(ValidationError, match="holds at most 6"):
        book(people["a"], waitlist=True, attendees=7)


# ---------------------------------------------------------------- promotion
def test_cancelling_promotes_the_first_in_line(conn, book, people):
    live = book(people["owner"])
    first = book(people["a"], waitlist=True)
    second = book(people["b"], waitlist=True)

    result = bs.cancel_booking(conn, live["id"], now=NOW)

    assert [p["id"] for p in result["promoted"]] == [first["id"]]
    assert status_of(conn, first["id"]) == "confirmed"
    after = bs.get_booking(conn, second["id"])
    assert (after["status"], after["waitlist_position"]) == ("waitlisted", 1)  # moved up


def test_entry_that_still_does_not_fit_keeps_its_place(conn, book, people):
    book(people["owner"], 10, 11)
    book(people["c"], 11, 12)                            # still in the way of 10-12
    long_wait = book(people["a"], 10, 12, waitlist=True)  # first in line, but needs 10-12
    short_wait = book(people["b"], 10, 11, waitlist=True)

    live = bs.list_bookings(conn, user_id=people["owner"])[0]
    result = bs.cancel_booking(conn, live["id"], now=NOW)

    assert [p["id"] for p in result["promoted"]] == [short_wait["id"]]
    assert status_of(conn, long_wait["id"]) == "waitlisted"


def test_leaving_the_waiting_list_promotes_nobody(conn, book, people):
    book(people["owner"])
    first = book(people["a"], waitlist=True)
    second = book(people["b"], waitlist=True)
    result = bs.cancel_booking(conn, first["id"], now=NOW)
    assert result["promoted"] == []
    assert bs.get_booking(conn, second["id"])["waitlist_position"] == 1


def test_delete_and_status_change_also_promote(conn, book, people):
    live = book(people["owner"], 10, 11)
    waiting = book(people["a"], 10, 11, waitlist=True)
    assert [p["id"] for p in bs.delete_booking(conn, live["id"], now=NOW)] == [waiting["id"]]

    live2 = book(people["owner"], 14, 15)
    waiting2 = book(people["b"], 14, 15, waitlist=True)
    result = bs.set_status(conn, live2["id"], "cancelled", now=NOW)
    assert [p["id"] for p in result["promoted"]] == [waiting2["id"]]


def test_moving_a_booking_offers_the_old_time_to_the_queue(conn, book, people):
    live = book(people["owner"], 10, 11)
    waiting = book(people["a"], 10, 11, waitlist=True)
    result = bs.update_booking(conn, live["id"], start_at=at(15), end_at=at(16), now=NOW)
    assert [p["id"] for p in result["promoted"]] == [waiting["id"]]


def test_entries_that_have_started_are_not_promoted(conn, book, people):
    live = book(people["owner"])
    waiting = book(people["a"], waitlist=True)
    result = bs.cancel_booking(conn, live["id"], now=at(10, 30))  # the slot has already begun
    assert result["promoted"] == []
    assert status_of(conn, waiting["id"]) == "waitlisted"


def test_waiting_entry_cannot_be_changed_or_set_by_status(conn, book, people):
    live = book(people["owner"])
    waiting = book(people["a"], waitlist=True)
    with pytest.raises(ValidationError, match="waiting-list entry cannot be changed"):
        bs.update_booking(conn, waiting["id"], attendees=2, now=NOW)
    with pytest.raises(ValidationError, match="join the waiting list when they are made"):
        bs.set_status(conn, live["id"], "waitlisted")


def test_list_waitlist_is_in_queue_order(conn, book, people, ids):
    book(people["owner"])
    first = book(people["a"], waitlist=True)
    second = book(people["b"], waitlist=True)
    rows = bs.list_waitlist(conn, resource_id=ids["room"])
    assert [(r["id"], r["waitlist_position"]) for r in rows] == [(first["id"], 1), (second["id"], 2)]
    assert [r["id"] for r in bs.list_waitlist(conn, user_id=people["b"])] == [second["id"]]


# ---------------------------------------------------------------- equipment approval
def test_students_equipment_booking_starts_pending(book, people, equipment):
    assert book(people["a"], resource_id=equipment)["status"] == "pending"
    # even if the caller asks for confirmed
    assert book(people["b"], 12, 13, resource_id=equipment, status="confirmed")["status"] == "pending"




def test_needs_approval_rule():
    assert bs.needs_approval("equipment", "student")
    assert not bs.needs_approval("equipment", "staff")
    assert not bs.needs_approval("equipment", "admin")
    assert not bs.needs_approval("study_room", "student")


def test_pending_request_holds_the_slot(book, people, equipment):
    book(people["a"], resource_id=equipment)
    with pytest.raises(BookingClashError):
        book(people["staff"], resource_id=equipment)


def test_approve_confirms_a_pending_booking(conn, book, people, equipment):
    pending = book(people["a"], resource_id=equipment)
    assert bs.approve_booking(conn, pending["id"])["status"] == "confirmed"
    with pytest.raises(ValidationError, match="Only pending bookings can be approved"):
        bs.approve_booking(conn, pending["id"])


def test_reject_cancels_and_gives_the_slot_to_the_queue(conn, book, people, equipment):
    pending = book(people["a"], resource_id=equipment)
    waiting = book(people["b"], resource_id=equipment, waitlist=True)
    result = bs.reject_booking(conn, pending["id"], now=NOW)
    assert status_of(conn, pending["id"]) == "cancelled"
    # the next student also needs approval, so they are promoted to pending
    assert [(p["id"], p["status"]) for p in result["promoted"]] == [(waiting["id"], "pending")]


def test_changing_an_approved_student_equipment_booking_needs_approval_again(conn, book, people, equipment):
    booking = book(people["a"], resource_id=equipment)
    bs.approve_booking(conn, booking["id"])
    bs.update_booking(conn, booking["id"], end_at=at(12), now=NOW)
    assert status_of(conn, booking["id"]) == "pending"

    staff_booking = book(people["staff"], 14, 15, resource_id=equipment)
    bs.update_booking(conn, staff_booking["id"], end_at=at(16), now=NOW)
    assert status_of(conn, staff_booking["id"]) == "confirmed"


def test_booking_made_by_an_admin_counts_as_approved(book, people, equipment):
    """An admin booking equipment for a student is the approval (approved=True)."""
    assert book(people["a"], resource_id=equipment, approved=True)["status"] == "confirmed"


def test_admin_changing_an_approved_booking_keeps_it_confirmed(conn, book, people, equipment):
    booking = book(people["a"], resource_id=equipment, approved=True)
    bs.update_booking(conn, booking["id"], end_at=at(12), approved=True, now=NOW)
    assert status_of(conn, booking["id"]) == "confirmed"
