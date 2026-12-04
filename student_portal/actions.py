"""Write operations for the CLR Portal, enforcing backend auth and booking rules.

Every mutating action checks `src.services.auth_service` permissions first, calls
`src.services.booking_service` inside `db.transaction(conn)`, and never leaves
lingering uncommitted transactions.
"""
from datetime import datetime, timedelta

from src.services import auth_service
from src.services import booking_service as bs
from student_portal import db
from student_portal.constants import LATE_CANCEL_HOURS


def is_late_cancellation(start_at, now=None):
    """Return True when cancelling now falls within 24 hours of `start_at`."""
    current = now or datetime.now()
    return (start_at - current) < timedelta(hours=LATE_CANCEL_HOURS)


def create_user_booking(
    conn,
    user,
    *,
    target_user_id=None,
    resource_id,
    start_at,
    end_at,
    reason=None,
    attendees=1,
    status="confirmed",
    now=None,
):
    """Create a booking after enforcing auth_service ownership and booking_service rules."""
    owner_id = auth_service.booking_owner(user, target_user_id)
    with db.transaction(conn):
        return bs.create_booking(
            conn,
            user_id=owner_id,
            resource_id=resource_id,
            start_at=start_at,
            end_at=end_at,
            reason=reason,
            attendees=attendees,
            status=status,
            now=now,
        )


def update_user_booking(
    conn,
    user,
    booking_id,
    *,
    start_at=None,
    end_at=None,
    attendees=None,
    now=None,
):
    """Update a booking's times/attendees after enforcing auth_service change rules."""
    current = bs.get_booking(conn, booking_id)
    auth_service.check_change_booking(user, current)
    with db.transaction(conn):
        return bs.update_booking(
            conn,
            booking_id,
            start_at=start_at,
            end_at=end_at,
            attendees=attendees,
            now=now,
        )


def cancel_user_booking(conn, user, booking_id):
    """Cancel a booking after enforcing auth_service change rules."""
    current = bs.get_booking(conn, booking_id)
    auth_service.check_change_booking(user, current)
    with db.transaction(conn):
        return bs.cancel_booking(conn, booking_id)
