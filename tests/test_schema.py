"""Tests for the PostgreSQL database schema (TDD: written before schema.sql).

They check that the database itself rejects bad data, so the rules hold even
if a bug slips into the Python code above it. Each check expects the specific
PostgreSQL error, e.g. ExclusionViolation for a booking clash.

All changes are rolled back after each test (see conftest.py).
"""
import pytest
from psycopg import errors

from src.constants import BOOKING_STATUSES, RESOURCE_TYPES, ROLES
from src.db import SCHEMA_FILE, run_sql_file

START = "2099-12-01 10:00:00"
END = "2099-12-01 11:00:00"


# --------------------------------------------------------------------------
# Structure
# --------------------------------------------------------------------------
def table_names(conn):
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
    ).fetchall()
    return {r["table_name"] for r in rows}


def test_expected_tables_exist(conn):
    assert table_names(conn) == {"departments", "courses", "users", "resources", "bookings"}


def test_merged_lookup_tables_are_gone(conn):
    """roles, resource_types and booking_statuses now live as enum columns."""
    assert not table_names(conn) & {"roles", "resource_types", "booking_statuses"}


@pytest.mark.parametrize(
    "enum_type, expected",
    [("user_role", ROLES), ("resource_type", RESOURCE_TYPES), ("booking_status", BOOKING_STATUSES)],
)
def test_enum_types_match_python_constants(conn, enum_type, expected):
    row = conn.execute(f"SELECT enum_range(NULL::{enum_type})::text[] AS vals").fetchone()
    assert tuple(row["vals"]) == expected


def column_names(conn, table):
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s",
        (table,),
    ).fetchall()
    return {r["column_name"] for r in rows}


def test_users_have_enrolled_flag_not_is_active(conn):
    cols = column_names(conn, "users")
    assert "enrolled" in cols
    assert "is_active" not in cols


def test_new_users_are_enrolled_by_default(conn, ids):
    row = conn.execute("SELECT enrolled FROM users WHERE id = %s", (ids["student"],)).fetchone()
    assert row["enrolled"] is True


def test_schema_file_can_be_rerun(conn):
    """schema.sql must rebuild cleanly over an existing schema.

    PostgreSQL DDL is transactional, so this is rolled back too.
    """
    run_sql_file(conn, SCHEMA_FILE)
    assert table_names(conn) == {"departments", "courses", "users", "resources", "bookings"}


def test_foreign_keys_are_enforced(conn):
    with pytest.raises(errors.ForeignKeyViolation):
        conn.execute(
            "INSERT INTO courses (code, name, department_id) VALUES ('TEST-X', 'Ghost', -1)"
        )


# --------------------------------------------------------------------------
# users.role
# --------------------------------------------------------------------------
@pytest.mark.parametrize("role", ROLES)
def test_every_allowed_role_is_accepted(conn, ids, role):
    course = ids["course"] if role == "student" else None
    conn.execute(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id) "
        "VALUES (%s, 'Person', %s, 'hash', %s, %s, %s)",
        (f"TEST-{role}", f"test-{role}@test.invalid", role, ids["dept"], course),
    )


def test_unknown_role_is_rejected(conn, ids):
    with pytest.raises(errors.InvalidTextRepresentation):
        conn.execute(
            "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id) "
            "VALUES ('TEST-X1', 'Hacker', 'h@test.invalid', 'hash', 'superuser', %s)",
            (ids["dept"],),
        )


def test_student_must_have_a_course(conn, ids):
    with pytest.raises(errors.CheckViolation, match="users_student_needs_course"):
        conn.execute(
            "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id) "
            "VALUES ('TEST-X2', 'No Course', 'nc@test.invalid', 'hash', 'student', %s)",
            (ids["dept"],),
        )


def test_email_is_unique_ignoring_case(conn, ids):
    with pytest.raises(errors.UniqueViolation):
        conn.execute(
            "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id) "
            "VALUES ('TEST-X3', 'Copy', 'TEST.STAFF@test.invalid', 'hash', 'staff', %s)",
            (ids["dept"],),
        )


# --------------------------------------------------------------------------
# resources.resource_type and capacity
# --------------------------------------------------------------------------
@pytest.mark.parametrize("resource_type", RESOURCE_TYPES)
def test_every_allowed_resource_type_is_accepted(conn, ids, resource_type):
    conn.execute(
        "INSERT INTO resources (name, resource_type, department_id, capacity) VALUES (%s, %s, %s, 1)",
        (f"TEST {resource_type}", resource_type, ids["dept"]),
    )


def test_unknown_resource_type_is_rejected(conn, ids):
    with pytest.raises(errors.InvalidTextRepresentation):
        conn.execute(
            "INSERT INTO resources (name, resource_type, department_id, capacity) "
            "VALUES ('TEST Pool table', 'games', %s, 4)",
            (ids["dept"],),
        )


def test_capacity_must_be_positive(conn, ids):
    with pytest.raises(errors.CheckViolation, match="resources_capacity_positive"):
        conn.execute(
            "INSERT INTO resources (name, resource_type, department_id, capacity) "
            "VALUES ('TEST Empty room', 'study_room', %s, 0)",
            (ids["dept"],),
        )


# --------------------------------------------------------------------------
# bookings: status, times, reason, attendees
# --------------------------------------------------------------------------
@pytest.mark.parametrize("status", BOOKING_STATUSES)
def test_every_allowed_status_is_accepted(add_booking, status):
    assert add_booking(START, END, status=status) > 0


def test_default_status_is_confirmed(conn, ids):
    row = conn.execute(
        "INSERT INTO bookings (user_id, resource_id, start_at, end_at) "
        "VALUES (%s, %s, %s, %s) RETURNING status",
        (ids["student"], ids["room"], START, END),
    ).fetchone()
    assert row["status"] == "confirmed"


def test_unknown_status_is_rejected(add_booking):
    with pytest.raises(errors.InvalidTextRepresentation):
        add_booking(START, END, status="maybe")


def test_end_must_be_after_start(add_booking):
    with pytest.raises(errors.CheckViolation, match="bookings_end_after_start"):
        add_booking(END, START)


def test_badly_formatted_datetime_is_rejected(add_booking):
    with pytest.raises(errors.InvalidDatetimeFormat):
        add_booking("01/13/2099 10am", END)


def test_reason_is_limited_to_255_characters(conn, ids):
    with pytest.raises(errors.StringDataRightTruncation):
        conn.execute(
            "INSERT INTO bookings (user_id, resource_id, start_at, end_at, reason) "
            "VALUES (%s, %s, %s, %s, %s)",
            (ids["student"], ids["room"], START, END, "x" * 256),
        )


def test_attendees_cannot_exceed_resource_capacity(add_booking):
    with pytest.raises(errors.CheckViolation, match="capacity"):
        add_booking(START, END, attendees=7)  # the test room holds 6


# --------------------------------------------------------------------------
# Booking clash detection (EXCLUDE constraint)
# --------------------------------------------------------------------------
def test_overlapping_booking_is_rejected(add_booking):
    add_booking(START, END)
    with pytest.raises(errors.ExclusionViolation, match="bookings_no_clash"):
        add_booking("2099-12-01 10:30:00", "2099-12-01 11:30:00")


def test_booking_inside_existing_booking_is_rejected(add_booking):
    add_booking(START, END)
    with pytest.raises(errors.ExclusionViolation):
        add_booking("2099-12-01 10:15:00", "2099-12-01 10:45:00")


def test_back_to_back_bookings_are_allowed(add_booking):
    add_booking(START, END)
    assert add_booking(END, "2099-12-01 12:00:00") > 0


def test_cancelled_booking_does_not_block_the_slot(add_booking):
    add_booking(START, END, status="cancelled")
    assert add_booking(START, END) > 0


def test_waitlisted_entries_do_not_block_the_slot(add_booking, ids):
    add_booking(START, END)
    assert add_booking(START, END, status="waitlisted", user=ids["staff"]) > 0
    assert add_booking(START, END, status="waitlisted") > 0  # several people can wait


def test_same_user_cannot_wait_twice_for_overlapping_times(add_booking):
    add_booking(START, END, status="waitlisted")
    with pytest.raises(errors.ExclusionViolation, match="bookings_one_waitlist_place"):
        add_booking("2099-12-01 10:30:00", "2099-12-01 11:30:00", status="waitlisted")


def test_promoting_a_waiting_entry_into_a_taken_slot_is_rejected(conn, add_booking, ids):
    add_booking(START, END)
    waiting = add_booking(START, END, status="waitlisted", user=ids["staff"])
    with pytest.raises(errors.ExclusionViolation, match="bookings_no_clash"):
        conn.execute("UPDATE bookings SET status = 'confirmed' WHERE id = %s", (waiting,))


def test_same_time_on_a_different_resource_is_allowed(add_booking, ids):
    add_booking(START, END)
    assert add_booking(START, END, resource=ids["lab"]) > 0


def test_moving_a_booking_onto_another_is_rejected(conn, add_booking):
    add_booking(START, END)
    second = add_booking("2099-12-01 14:00:00", "2099-12-01 15:00:00")
    with pytest.raises(errors.ExclusionViolation):
        conn.execute(
            "UPDATE bookings SET start_at = %s, end_at = %s WHERE id = %s", (START, END, second)
        )


def test_reactivating_a_cancelled_booking_into_a_taken_slot_is_rejected(conn, add_booking):
    cancelled = add_booking(START, END, status="cancelled")
    add_booking(START, END)
    with pytest.raises(errors.ExclusionViolation):
        conn.execute("UPDATE bookings SET status = 'confirmed' WHERE id = %s", (cancelled,))


def test_a_booking_can_be_edited_without_clashing_with_itself(conn, add_booking):
    booking = add_booking(START, END)
    conn.execute("UPDATE bookings SET end_at = '2099-12-01 11:30:00' WHERE id = %s", (booking,))


# --------------------------------------------------------------------------
# Basic CRUD on the core table
# --------------------------------------------------------------------------
def test_booking_crud_round_trip(conn, add_booking):
    booking_id = add_booking(START, END)  # Create

    row = conn.execute("SELECT * FROM bookings WHERE id = %s", (booking_id,)).fetchone()  # Read
    assert row["status"] == "confirmed"
    assert row["reason"] == "Group project"

    conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = %s", (booking_id,))  # Update
    row = conn.execute("SELECT status FROM bookings WHERE id = %s", (booking_id,)).fetchone()
    assert row["status"] == "cancelled"

    conn.execute("DELETE FROM bookings WHERE id = %s", (booking_id,))  # Delete
    assert conn.execute("SELECT 1 FROM bookings WHERE id = %s", (booking_id,)).fetchone() is None


def test_updated_at_changes_on_update(conn, add_booking):
    booking_id = add_booking(START, END)
    conn.execute("UPDATE bookings SET updated_at = '2000-01-01' WHERE id = %s", (booking_id,))
    row = conn.execute("SELECT updated_at FROM bookings WHERE id = %s", (booking_id,)).fetchone()
    assert row["updated_at"].year > 2000  # the trigger overwrote the old value


def test_user_with_bookings_cannot_be_hard_deleted(conn, ids, add_booking):
    """History is kept: un-enrol users (enrolled = FALSE) instead of deleting them."""
    add_booking(START, END)
    # ON DELETE RESTRICT is reported as RestrictViolation (23001) by newer
    # PostgreSQL versions and as ForeignKeyViolation (23503) by older ones.
    with pytest.raises(
        (errors.RestrictViolation, errors.ForeignKeyViolation), match="bookings_user_id_fkey"
    ):
        conn.execute("DELETE FROM users WHERE id = %s", (ids["student"],))
