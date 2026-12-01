"""Booking operations: create, read, update, cancel, delete, availability.

Business rules are checked here first so users get clear messages. The
database constraints (clash EXCLUDE, capacity trigger, CHECKs) stay as a
safety net, and their errors are translated into the same friendly errors.

Functions never commit: the caller commits or rolls back.
"""
from datetime import datetime, time, timedelta

from psycopg import errors as pg_errors

from src.constants import (
    BOOKING_STATUSES,
    CLOSING_HOUR,
    FREES_SLOT_STATUS,
    MAX_BOOKING_HOURS,
    MAX_REASON_LENGTH,
    OPEN_STATUSES,
    OPENING_HOUR,
)
from src.errors import BookingClashError, NotFoundError, ValidationError

BOOKING_DETAIL_SQL = """
    SELECT b.*,
           r.name          AS resource_name,
           r.resource_type AS resource_type,
           r.location      AS resource_location,
           u.full_name     AS user_name,
           u.university_id AS user_university_id,
           c.code          AS course_code
    FROM bookings b
    JOIN resources r ON r.id = b.resource_id
    JOIN users u     ON u.id = b.user_id
    LEFT JOIN courses c ON c.id = u.course_id
"""


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------
def _fmt(dt):
    return dt.strftime("%a %d %b %H:%M")


def validate_times(start_at, end_at, now=None):
    """Check the opening-hours, length and not-in-the-past rules."""
    if end_at <= start_at:
        raise ValidationError("The end time must be after the start time.")
    if start_at.date() != end_at.date():
        raise ValidationError("A booking must start and end on the same day.")
    opens = datetime.combine(start_at.date(), time(OPENING_HOUR))
    closes = datetime.combine(start_at.date(), time(CLOSING_HOUR))
    if start_at < opens or end_at > closes:
        raise ValidationError(
            f"Bookings must be between {OPENING_HOUR:02d}:00 and {CLOSING_HOUR:02d}:00."
        )
    if end_at - start_at > timedelta(hours=MAX_BOOKING_HOURS):
        raise ValidationError(f"A booking can last at most {MAX_BOOKING_HOURS} hours.")
    if now is not None and start_at < now:
        raise ValidationError("A booking cannot start in the past.")


def _clean_reason(reason):
    if reason is None:
        return None
    reason = reason.strip()
    if len(reason) > MAX_REASON_LENGTH:
        raise ValidationError(f"The reason can be at most {MAX_REASON_LENGTH} characters.")
    return reason or None


def _get_resource(conn, resource_id):
    row = conn.execute(
        "SELECT id, name, capacity, is_active FROM resources WHERE id = %s", (resource_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError("Resource not found.")
    return row


def _check_user(conn, user_id):
    row = conn.execute("SELECT enrolled FROM users WHERE id = %s", (user_id,)).fetchone()
    if row is None:
        raise NotFoundError("User not found.")
    if not row["enrolled"]:
        raise ValidationError("This user is not enrolled and cannot make bookings.")


def _check_attendees(resource, attendees):
    if attendees < 1:
        raise ValidationError("There must be at least 1 attendee.")
    if attendees > resource["capacity"]:
        raise ValidationError(
            f"{resource['name']} holds at most {resource['capacity']} people."
        )


def _raise_clash(conflicts):
    times = ", ".join(f"{_fmt(c['start_at'])}-{c['end_at']:%H:%M}" for c in conflicts)
    raise BookingClashError(
        f"This resource is already booked at that time ({times}).", conflicts
    )


def _write(conn, sql, params, resource_id, start_at, end_at, exclude_id=None):
    """Run an INSERT/UPDATE, turning database rule violations into friendly errors.

    The write runs inside a savepoint: if the database rejects it, only the
    write is undone and the connection stays usable for the follow-up query.
    """
    conn.execute("SAVEPOINT booking_write")
    try:
        row = conn.execute(sql, params).fetchone()
    except pg_errors.ExclusionViolation:
        # Someone else booked the slot between our check and the write.
        conn.execute("ROLLBACK TO SAVEPOINT booking_write")
        _raise_clash(find_clashes(conn, resource_id, start_at, end_at, exclude_id))
    except pg_errors.CheckViolation as exc:
        conn.execute("ROLLBACK TO SAVEPOINT booking_write")
        raise ValidationError(str(exc).split("\n")[0]) from None
    conn.execute("RELEASE SAVEPOINT booking_write")
    return row


# ---------------------------------------------------------------------------
# Clashes and availability
# ---------------------------------------------------------------------------
def find_clashes(conn, resource_id, start_at, end_at, exclude_id=None):
    """Bookings (not cancelled) on this resource that overlap [start_at, end_at)."""
    return conn.execute(
        """
        SELECT id, user_id, status, start_at, end_at
        FROM bookings
        WHERE resource_id = %s
          AND status <> %s
          AND start_at < %s AND %s < end_at
          AND (%s::int IS NULL OR id <> %s::int)
        ORDER BY start_at
        """,
        (resource_id, FREES_SLOT_STATUS, end_at, start_at, exclude_id, exclude_id),
    ).fetchall()


def find_available_resources(conn, start_at, end_at, resource_type=None, min_capacity=1):
    """Active resources that are free for the whole of [start_at, end_at)."""
    validate_times(start_at, end_at)
    return conn.execute(
        """
        SELECT r.id, r.name, r.resource_type, r.location, r.capacity
        FROM resources r
        WHERE r.is_active
          AND r.capacity >= %s
          AND (%s::resource_type IS NULL OR r.resource_type = %s::resource_type)
          AND NOT EXISTS (
                SELECT 1 FROM bookings b
                WHERE b.resource_id = r.id
                  AND b.status <> %s
                  AND b.start_at < %s AND %s < b.end_at)
        ORDER BY r.resource_type, r.name
        """,
        (min_capacity, resource_type, resource_type, FREES_SLOT_STATUS, end_at, start_at),
    ).fetchall()


def free_slots(conn, resource_id, day):
    """Free (start, end) periods for a resource on one day, within opening hours."""
    _get_resource(conn, resource_id)
    opens = datetime.combine(day, time(OPENING_HOUR))
    closes = datetime.combine(day, time(CLOSING_HOUR))
    taken = conn.execute(
        """
        SELECT start_at, end_at FROM bookings
        WHERE resource_id = %s AND status <> %s
          AND start_at < %s AND %s < end_at
        ORDER BY start_at
        """,
        (resource_id, FREES_SLOT_STATUS, closes, opens),
    ).fetchall()

    slots, cursor = [], opens
    for b in taken:
        if b["start_at"] > cursor:
            slots.append((cursor, b["start_at"]))
        cursor = max(cursor, b["end_at"])
    if cursor < closes:
        slots.append((cursor, closes))
    return slots


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------
def create_booking(
    conn,
    *,
    user_id,
    resource_id,
    start_at,
    end_at,
    reason=None,
    attendees=1,
    status="confirmed",
    now=None,
):
    """Create a booking and return it. `now` defaults to the current time."""
    if status not in OPEN_STATUSES:
        raise ValidationError("A new booking's status must be pending or confirmed.")
    validate_times(start_at, end_at, now or datetime.now())
    reason = _clean_reason(reason)
    resource = _get_resource(conn, resource_id)
    if not resource["is_active"]:
        raise ValidationError(f"{resource['name']} is no longer available for booking.")
    _check_user(conn, user_id)
    _check_attendees(resource, attendees)

    conflicts = find_clashes(conn, resource_id, start_at, end_at)
    if conflicts:
        _raise_clash(conflicts)

    return _write(
        conn,
        """
        INSERT INTO bookings (user_id, resource_id, status, start_at, end_at, reason, attendees)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING *
        """,
        (user_id, resource_id, status, start_at, end_at, reason, attendees),
        resource_id, start_at, end_at,
    )


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------
def get_booking(conn, booking_id):
    """One booking with resource, user and course details."""
    row = conn.execute(BOOKING_DETAIL_SQL + " WHERE b.id = %s", (booking_id,)).fetchone()
    if row is None:
        raise NotFoundError("Booking not found.")
    return row


def list_bookings(
    conn,
    *,
    user_id=None,
    resource_id=None,
    status=None,
    date_from=None,
    date_to=None,
    limit=200,
    offset=0,
):
    """Bookings matching the filters, newest first. Dates are inclusive."""
    if status is not None and status not in BOOKING_STATUSES:
        raise ValidationError(f"Unknown status: {status}.")
    return conn.execute(
        BOOKING_DETAIL_SQL
        + """
        WHERE (%(user_id)s::int IS NULL OR b.user_id = %(user_id)s::int)
          AND (%(resource_id)s::int IS NULL OR b.resource_id = %(resource_id)s::int)
          AND (%(status)s::booking_status IS NULL OR b.status = %(status)s::booking_status)
          AND (%(date_from)s::date IS NULL OR b.start_at >= %(date_from)s::date)
          AND (%(date_to)s::date IS NULL OR b.start_at < %(date_to)s::date + 1)
        ORDER BY b.start_at DESC, b.id DESC
        LIMIT %(limit)s OFFSET %(offset)s
        """,
        {
            "user_id": user_id,
            "resource_id": resource_id,
            "status": status,
            "date_from": date_from,
            "date_to": date_to,
            "limit": limit,
            "offset": offset,
        },
    ).fetchall()


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------
_UNCHANGED = object()


def update_booking(
    conn,
    booking_id,
    *,
    start_at=None,
    end_at=None,
    resource_id=None,
    reason=_UNCHANGED,
    attendees=None,
    now=None,
):
    """Change a pending/confirmed booking. Omitted fields keep their value."""
    current = get_booking(conn, booking_id)
    if current["status"] not in OPEN_STATUSES:
        raise ValidationError(f"A {current['status']} booking cannot be changed.")

    new_start = start_at or current["start_at"]
    new_end = end_at or current["end_at"]
    new_resource_id = resource_id or current["resource_id"]
    new_attendees = attendees if attendees is not None else current["attendees"]
    new_reason = current["reason"] if reason is _UNCHANGED else _clean_reason(reason)

    times_changed = (new_start, new_end) != (current["start_at"], current["end_at"])
    validate_times(new_start, new_end, (now or datetime.now()) if times_changed else None)
    resource = _get_resource(conn, new_resource_id)
    if new_resource_id != current["resource_id"] and not resource["is_active"]:
        raise ValidationError(f"{resource['name']} is no longer available for booking.")
    _check_attendees(resource, new_attendees)

    conflicts = find_clashes(conn, new_resource_id, new_start, new_end, exclude_id=booking_id)
    if conflicts:
        _raise_clash(conflicts)

    return _write(
        conn,
        """
        UPDATE bookings
        SET start_at = %s, end_at = %s, resource_id = %s, reason = %s, attendees = %s
        WHERE id = %s
        RETURNING *
        """,
        (new_start, new_end, new_resource_id, new_reason, new_attendees, booking_id),
        new_resource_id, new_start, new_end, exclude_id=booking_id,
    )


# ---------------------------------------------------------------------------
# Status changes and delete
# ---------------------------------------------------------------------------
def cancel_booking(conn, booking_id):
    """Cancel a pending/confirmed booking (frees the slot, keeps the history)."""
    current = get_booking(conn, booking_id)
    if current["status"] == "cancelled":
        raise ValidationError("This booking is already cancelled.")
    if current["status"] not in OPEN_STATUSES:
        raise ValidationError(f"A {current['status']} booking cannot be cancelled.")
    return conn.execute(
        "UPDATE bookings SET status = 'cancelled' WHERE id = %s RETURNING *", (booking_id,)
    ).fetchone()


def set_status(conn, booking_id, status):
    """Set any status, e.g. staff marking a booking completed or no_show."""
    if status not in BOOKING_STATUSES:
        raise ValidationError(f"Unknown status: {status}.")
    current = get_booking(conn, booking_id)
    return _write(
        conn,
        "UPDATE bookings SET status = %s WHERE id = %s RETURNING *",
        (status, booking_id),
        current["resource_id"], current["start_at"], current["end_at"], exclude_id=booking_id,
    )


def delete_booking(conn, booking_id):
    """Permanently delete a booking (admin only; normally cancel instead)."""
    deleted = conn.execute("DELETE FROM bookings WHERE id = %s RETURNING id", (booking_id,)).fetchone()
    if deleted is None:
        raise NotFoundError("Booking not found.")
