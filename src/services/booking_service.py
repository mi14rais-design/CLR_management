"""Booking operations: create, read, update, cancel, delete, availability,
the waiting list and approvals.

Business rules are checked here first so users get clear messages. The
database constraints (clash EXCLUDE, capacity trigger, CHECKs) stay as a
safety net, and their errors are translated into the same friendly errors.

Waiting list: when a slot is taken, create_booking(..., waitlist=True) adds a
'waitlisted' row instead of failing. It doesn't hold the slot. Whenever a slot
is freed (cancel, reject, delete, a status change to cancelled, or a booking
moved to another time) promote_waitlist() moves the oldest waiting entries
that now fit into a real booking. Queue order is first come, first served
(created_at); an entry that still doesn't fit is skipped, not blocked on.

Approval: bookings that need_approval() (students booking equipment) start as
'pending' and hold the slot until an admin approves or rejects them. Callers
pass approved=True when an admin makes or changes the booking, since an admin
is the approver.

Functions never commit: the caller commits or rolls back.
"""
from datetime import datetime, time, timedelta

from psycopg import errors as pg_errors

from src.constants import (
    APPROVAL_RESOURCE_TYPES,
    APPROVAL_ROLES,
    BOOKING_STATUSES,
    CANCELLABLE_STATUSES,
    CLOSING_HOUR,
    MAX_BOOKING_HOURS,
    MAX_REASON_LENGTH,
    NON_BLOCKING_STATUSES,
    OPEN_STATUSES,
    OPENING_HOUR,
    WAITLISTED,
)
from src.errors import BookingClashError, NotFoundError, ValidationError

# Namespace for the per-resource booking lock (see _lock_resource); any fixed
# number works, it just keeps these locks apart from other advisory locks.
RESOURCE_LOCK_NAMESPACE = 4250

# How often _write retries after PostgreSQL cancels it to break a deadlock
MAX_WRITE_ATTEMPTS = 5
BUSY_MESSAGE = "Several people are booking this resource right now. Please try again in a moment."

# SQL condition: the booking holds its time slot (it isn't cancelled or waitlisted).
# Built from constants only, never from user input.
HOLDS_SLOT = "status NOT IN (" + ", ".join(f"'{s}'" for s in NON_BLOCKING_STATUSES) + ")"

BOOKING_DETAIL_SQL = """
    SELECT b.*,
           r.name          AS resource_name,
           r.resource_type AS resource_type,
           r.location      AS resource_location,
           u.full_name     AS user_name,
           u.university_id AS user_university_id,
           u.role          AS user_role,
           c.code          AS course_code,
           -- place in the queue (1 = next in line) for waiting-list entries
           CASE WHEN b.status = 'waitlisted' THEN (
               SELECT COUNT(*) + 1 FROM bookings w
               WHERE w.status = 'waitlisted' AND w.resource_id = b.resource_id
                 AND w.start_at < b.end_at AND b.start_at < w.end_at
                 AND (w.created_at, w.id) < (b.created_at, b.id)
           ) END AS waitlist_position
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
        "SELECT id, name, resource_type, capacity, is_active FROM resources WHERE id = %s",
        (resource_id,),
    ).fetchone()
    if row is None:
        raise NotFoundError("Resource not found.")
    return row


def _check_user(conn, user_id):
    """The user a booking is for (id, role, enrolled); they must be enrolled."""
    row = conn.execute("SELECT id, role, enrolled FROM users WHERE id = %s", (user_id,)).fetchone()
    if row is None:
        raise NotFoundError("User not found.")
    if not row["enrolled"]:
        raise ValidationError("This user is not enrolled and cannot make bookings.")
    return row


def needs_approval(resource_type, role):
    """True if a booking of this resource type for a user with this role must
    be approved by staff or an admin (students booking equipment)."""
    return resource_type in APPROVAL_RESOURCE_TYPES and role in APPROVAL_ROLES


def _check_attendees(resource, attendees):
    if attendees < 1:
        raise ValidationError("There must be at least 1 attendee.")
    if attendees > resource["capacity"]:
        raise ValidationError(
            f"{resource['name']} holds at most {resource['capacity']} people "
            f"({attendees} requested)."
        )


def _raise_clash(conflicts):
    times = ", ".join(f"{_fmt(c['start_at'])}-{c['end_at']:%H:%M}" for c in conflicts)
    raise BookingClashError(
        f"This resource is already booked at that time ({times}).", conflicts
    )


def _lock_resource(conn, resource_id):
    """Make bookings for one resource take turns.

    Called before the clash check. The lock lasts until the transaction is
    committed or rolled back, so a second booking for the same resource waits
    here, then its clash check sees the first booking and it gets the normal
    clash error. Without it, simultaneous bookings all pass the check at once
    and the database has to sort them out, which can deadlock. Bookings for
    other resources don't wait. The clash constraint still guards every write.
    """
    conn.execute("SELECT pg_advisory_xact_lock(%s, %s)", (RESOURCE_LOCK_NAMESPACE, resource_id))


def _write(conn, sql, params, resource_id, start_at, end_at, exclude_id=None):
    """Run an INSERT/UPDATE, turning database rule violations into friendly errors.

    The write runs inside a savepoint: if the database rejects it, only the
    write is undone and the connection stays usable for the follow-up query.

    Deadlocks: when bookings for overlapping times are saved at the same
    instant, each can end up waiting for the other's clash check, and
    PostgreSQL cancels one of them ("deadlock detected"). That one is undone
    and tried again: it then goes through, or waits for the other and gets the
    normal clash error. If it keeps happening the user is asked to try again.
    """
    conn.execute("SAVEPOINT booking_write")
    for _attempt in range(MAX_WRITE_ATTEMPTS):
        try:
            row = conn.execute(sql, params).fetchone()
        except pg_errors.DeadlockDetected:
            conn.execute("ROLLBACK TO SAVEPOINT booking_write")
            continue
        except pg_errors.ExclusionViolation as exc:
            conn.execute("ROLLBACK TO SAVEPOINT booking_write")
            if exc.diag.constraint_name == "bookings_one_waitlist_place":
                raise ValidationError("You are already on the waiting list for that time.") from None
            # Someone else booked the slot between our check and the write.
            _raise_clash(find_clashes(conn, resource_id, start_at, end_at, exclude_id))
        except pg_errors.CheckViolation as exc:
            conn.execute("ROLLBACK TO SAVEPOINT booking_write")
            raise ValidationError(str(exc).split("\n")[0]) from None
        conn.execute("RELEASE SAVEPOINT booking_write")
        return row
    conn.execute("RELEASE SAVEPOINT booking_write")
    raise ValidationError(BUSY_MESSAGE)


# ---------------------------------------------------------------------------
# Clashes and availability
# ---------------------------------------------------------------------------
def find_clashes(conn, resource_id, start_at, end_at, exclude_id=None):
    """Bookings holding a slot on this resource that overlap [start_at, end_at)."""
    return conn.execute(
        f"""
        SELECT id, user_id, status, start_at, end_at
        FROM bookings
        WHERE resource_id = %s
          AND {HOLDS_SLOT}
          AND start_at < %s AND %s < end_at
          AND (%s::int IS NULL OR id <> %s::int)
        ORDER BY start_at
        """,
        (resource_id, end_at, start_at, exclude_id, exclude_id),
    ).fetchall()


def find_available_resources(conn, start_at, end_at, resource_type=None, min_capacity=1):
    """Active resources that are free for the whole of [start_at, end_at)."""
    validate_times(start_at, end_at)
    return conn.execute(
        f"""
        SELECT r.id, r.name, r.resource_type, r.location, r.capacity
        FROM resources r
        WHERE r.is_active
          AND r.capacity >= %s
          AND (%s::resource_type IS NULL OR r.resource_type = %s::resource_type)
          AND NOT EXISTS (
                SELECT 1 FROM bookings b
                WHERE b.resource_id = r.id
                  AND b.{HOLDS_SLOT}
                  AND b.start_at < %s AND %s < b.end_at)
        ORDER BY r.resource_type, r.name
        """,
        (min_capacity, resource_type, resource_type, end_at, start_at),
    ).fetchall()


def free_slots(conn, resource_id, day):
    """Free (start, end) periods for a resource on one day, within opening hours."""
    _get_resource(conn, resource_id)
    opens = datetime.combine(day, time(OPENING_HOUR))
    closes = datetime.combine(day, time(CLOSING_HOUR))
    taken = conn.execute(
        f"""
        SELECT start_at, end_at FROM bookings
        WHERE resource_id = %s AND {HOLDS_SLOT}
          AND start_at < %s AND %s < end_at
        ORDER BY start_at
        """,
        (resource_id, closes, opens),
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
    waitlist=False,
    approved=False,
    now=None,
):
    """Create a booking and return it. `now` defaults to the current time.

    If the booking needs approval (see needs_approval) its status is 'pending'
    whatever `status` says, unless `approved` is True (an admin is making it). If the slot is taken and `waitlist` is True, the
    booking joins the waiting list (status 'waitlisted') instead of failing;
    the returned row's waitlist_position says where it is in the queue.
    """
    if status not in OPEN_STATUSES:
        raise ValidationError("A new booking's status must be pending or confirmed.")
    validate_times(start_at, end_at, now or datetime.now())
    reason = _clean_reason(reason)
    resource = _get_resource(conn, resource_id)
    if not resource["is_active"]:
        raise ValidationError(f"{resource['name']} is no longer available for booking.")
    user = _check_user(conn, user_id)
    _check_attendees(resource, attendees)
    if needs_approval(resource["resource_type"], user["role"]) and not approved:
        status = "pending"

    def insert(new_status):
        row = _write(
            conn,
            """
            INSERT INTO bookings (user_id, resource_id, status, start_at, end_at, reason, attendees)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (user_id, resource_id, new_status, start_at, end_at, reason, attendees),
            resource_id, start_at, end_at,
        )
        return get_booking(conn, row["id"])

    _lock_resource(conn, resource_id)
    conflicts = find_clashes(conn, resource_id, start_at, end_at)
    if conflicts:
        if not waitlist:
            _raise_clash(conflicts)
        return _join_waitlist(conn, insert, user_id, conflicts)
    try:
        return insert(status)
    except BookingClashError as exc:
        # Someone took the slot a moment ago, between our check and the insert
        if not waitlist:
            raise
        return _join_waitlist(conn, insert, user_id, exc.conflicts)


def _join_waitlist(conn, insert, user_id, conflicts):
    if any(c["user_id"] == user_id for c in conflicts):
        raise ValidationError("You already have this resource booked at an overlapping time.")
    return insert(WAITLISTED)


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
def update_booking(conn, booking_id, *, start_at=None, end_at=None, attendees=None,
                   approved=False, now=None):
    """Change a pending/confirmed booking's start, end or number of attendees.

    Only these three can change; the resource, user and reason are fixed once
    booked (cancel and rebook to change them). Omitted fields keep their value.
    Attendees must stay between 1 and the resource's capacity.

    A confirmed booking that needs approval goes back to 'pending' when it is
    changed, so an approved request can't be stretched afterwards, unless
    `approved` is True (an admin is making the change). If the
    booking moves, the time it gave up is offered to the waiting list; the
    returned row's "promoted" lists any waiting entries that got a booking.
    """
    if start_at is None and end_at is None and attendees is None:
        raise ValidationError("Nothing to change: give a new start, end or number of attendees.")

    current = get_booking(conn, booking_id)
    if current["status"] == WAITLISTED:
        raise ValidationError(
            "A waiting-list entry cannot be changed. Cancel it and join the waiting list "
            "again for the new time."
        )
    if current["status"] not in OPEN_STATUSES:
        raise ValidationError(f"A {current['status']} booking cannot be changed.")

    new_start = start_at or current["start_at"]
    new_end = end_at or current["end_at"]
    new_attendees = attendees if attendees is not None else current["attendees"]

    times_changed = (new_start, new_end) != (current["start_at"], current["end_at"])
    validate_times(new_start, new_end, (now or datetime.now()) if times_changed else None)
    _check_attendees(_get_resource(conn, current["resource_id"]), new_attendees)

    _lock_resource(conn, current["resource_id"])
    conflicts = find_clashes(conn, current["resource_id"], new_start, new_end, exclude_id=booking_id)
    if conflicts:
        _raise_clash(conflicts)

    new_status = current["status"]
    if (new_status == "confirmed" and not approved
            and needs_approval(current["resource_type"], current["user_role"])):
        new_status = "pending"

    row = _write(
        conn,
        """
        UPDATE bookings
        SET start_at = %s, end_at = %s, attendees = %s, status = %s
        WHERE id = %s
        RETURNING *
        """,
        (new_start, new_end, new_attendees, new_status, booking_id),
        current["resource_id"], new_start, new_end, exclude_id=booking_id,
    )
    row["promoted"] = (
        promote_waitlist(conn, current["resource_id"], current["start_at"], current["end_at"], now)
        if times_changed else []
    )
    return row


# ---------------------------------------------------------------------------
# Status changes and delete
# ---------------------------------------------------------------------------
def _holds_slot(status):
    return status not in NON_BLOCKING_STATUSES


def cancel_booking(conn, booking_id, now=None):
    """Cancel a booking or leave the waiting list (frees the slot, keeps the history).

    The returned row's "promoted" lists waiting-list entries that got the freed slot.
    """
    current = get_booking(conn, booking_id)
    if current["status"] == "cancelled":
        raise ValidationError("This booking is already cancelled.")
    if current["status"] not in CANCELLABLE_STATUSES:
        raise ValidationError(f"A {current['status']} booking cannot be cancelled.")
    row = conn.execute(
        "UPDATE bookings SET status = 'cancelled' WHERE id = %s RETURNING *", (booking_id,)
    ).fetchone()
    row["promoted"] = (
        promote_waitlist(conn, current["resource_id"], current["start_at"], current["end_at"], now)
        if _holds_slot(current["status"]) else []
    )
    return row


def set_status(conn, booking_id, status, now=None):
    """Set any status, e.g. staff marking a booking completed or no_show.

    Entries join the waiting list only through create_booking(waitlist=True),
    so 'waitlisted' can't be set here. If the change frees the slot, waiting
    entries are promoted ("promoted" in the returned row).
    """
    if status not in BOOKING_STATUSES:
        raise ValidationError(f"Unknown status: {status}.")
    if status == WAITLISTED:
        raise ValidationError("Bookings join the waiting list when they are made (book --waitlist).")
    current = get_booking(conn, booking_id)
    _lock_resource(conn, current["resource_id"])
    row = _write(
        conn,
        "UPDATE bookings SET status = %s WHERE id = %s RETURNING *",
        (status, booking_id),
        current["resource_id"], current["start_at"], current["end_at"], exclude_id=booking_id,
    )
    frees_slot = _holds_slot(current["status"]) and not _holds_slot(status)
    row["promoted"] = (
        promote_waitlist(conn, current["resource_id"], current["start_at"], current["end_at"], now)
        if frees_slot else []
    )
    return row


def delete_booking(conn, booking_id, now=None):
    """Permanently delete a booking (admin only; normally cancel instead).

    Returns the waiting-list entries that were promoted into the freed slot.
    """
    deleted = conn.execute(
        "DELETE FROM bookings WHERE id = %s RETURNING resource_id, status, start_at, end_at",
        (booking_id,),
    ).fetchone()
    if deleted is None:
        raise NotFoundError("Booking not found.")
    if not _holds_slot(deleted["status"]):
        return []
    return promote_waitlist(conn, deleted["resource_id"], deleted["start_at"], deleted["end_at"], now)


# ---------------------------------------------------------------------------
# Waiting list
# ---------------------------------------------------------------------------
def promote_waitlist(conn, resource_id, start_at, end_at, now=None):
    """Give a freed slot to the waiting list and return the promoted bookings.

    Looks at waiting entries for this resource that overlap the freed time
    [start_at, end_at) and haven't started yet, oldest first. Each one that now
    fits (no clash) becomes a booking: 'pending' if it needs approval, otherwise
    'confirmed'. One that still doesn't fit keeps its place in the queue.

    The rows are locked (FOR UPDATE) so two cancellations at the same moment
    can't promote the same entry twice, and the clash constraint still guards
    every promotion.
    """
    now = now or datetime.now()
    _lock_resource(conn, resource_id)
    waiting = conn.execute(
        """
        SELECT b.id, b.start_at, b.end_at, u.role, u.enrolled, r.resource_type, r.is_active
        FROM bookings b
        JOIN users u ON u.id = b.user_id
        JOIN resources r ON r.id = b.resource_id
        WHERE b.resource_id = %s AND b.status = 'waitlisted'
          AND b.start_at < %s AND %s < b.end_at
          AND b.start_at >= %s
        ORDER BY b.created_at, b.id
        FOR UPDATE OF b
        """,
        (resource_id, end_at, start_at, now),
    ).fetchall()

    promoted = []
    for w in waiting:
        if not (w["enrolled"] and w["is_active"]):
            continue
        if find_clashes(conn, resource_id, w["start_at"], w["end_at"], exclude_id=w["id"]):
            continue
        new_status = "pending" if needs_approval(w["resource_type"], w["role"]) else "confirmed"
        try:
            _write(
                conn,
                "UPDATE bookings SET status = %s WHERE id = %s RETURNING id",
                (new_status, w["id"]),
                resource_id, w["start_at"], w["end_at"], exclude_id=w["id"],
            )
        except BookingClashError:
            continue  # taken a moment ago by someone else; stay in the queue
        promoted.append(get_booking(conn, w["id"]))
    return promoted


def list_waitlist(conn, resource_id=None, user_id=None, day=None):
    """Waiting-list entries with their queue position, in queue order."""
    return conn.execute(
        BOOKING_DETAIL_SQL
        + """
        WHERE b.status = 'waitlisted'
          AND (%(resource_id)s::int IS NULL OR b.resource_id = %(resource_id)s::int)
          AND (%(user_id)s::int IS NULL OR b.user_id = %(user_id)s::int)
          AND (%(day)s::date IS NULL OR b.start_at::date = %(day)s::date)
        ORDER BY b.resource_id, b.start_at, b.created_at, b.id
        """,
        {"resource_id": resource_id, "user_id": user_id, "day": day},
    ).fetchall()


# ---------------------------------------------------------------------------
# Approvals
# ---------------------------------------------------------------------------
def approve_booking(conn, booking_id):
    """Confirm a pending booking (admins only; see auth_service.check_approve_booking)."""
    current = get_booking(conn, booking_id)
    if current["status"] != "pending":
        raise ValidationError(f"Only pending bookings can be approved (this one is {current['status']}).")
    conn.execute("UPDATE bookings SET status = 'confirmed' WHERE id = %s", (booking_id,))
    return get_booking(conn, booking_id)


def reject_booking(conn, booking_id, now=None):
    """Turn down a pending booking: it is cancelled and the slot goes to the waiting list."""
    current = get_booking(conn, booking_id)
    if current["status"] != "pending":
        raise ValidationError(f"Only pending bookings can be rejected (this one is {current['status']}).")
    return cancel_booking(conn, booking_id, now)
