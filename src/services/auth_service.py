"""Login and role-based access rules.

Who can do what:

    Action                                  student     staff       admin
    --------------------------------------  ----------  ----------  -----
    View resources, free slots, availability   yes         yes        yes
    View bookings                           own only    all         all
    View the user list                      no          no          yes
    Create a booking / join a waiting list  for self    for self    for anyone
    View waiting lists                      own only    all         all
    Update / cancel a booking               own only    own only    any
    Approve / reject a pending booking      no          no          yes
    Permanently delete a booking            no          no          yes
    Set any status                          no          no          yes

Students and staff remove a booking by cancelling it (the history is kept);
only admins can delete one permanently. Students' equipment bookings start as
pending and need an admin to approve them (staff and admin equipment bookings
don't); a booking an admin makes or changes for a student counts as approved.

The functions below raise PermissionDeniedError when a rule is broken. Call
them before the matching booking_service function; they never commit.
`user` is the row returned by authenticate() / get_user().
"""
from werkzeug.security import check_password_hash

from src.errors import AuthenticationError, NotFoundError, PermissionDeniedError

USER_SQL = """
    SELECT id, university_id, full_name, email, role, enrolled, password_hash
    FROM users
"""


def _public(row):
    """The user row without the password hash."""
    return {k: v for k, v in row.items() if k != "password_hash"}


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
def authenticate(conn, login, password):
    """Check a university ID or email plus password and return the user.

    The same message is used for an unknown login and a wrong password, so it
    doesn't reveal which accounts exist.
    """
    login = (login or "").strip()
    row = conn.execute(
        USER_SQL + " WHERE university_id = %s OR lower(email) = lower(%s)", (login, login)
    ).fetchone()
    if row is None or not check_password_hash(row["password_hash"], password or ""):
        raise AuthenticationError("Invalid university ID/email or password.")
    return _public(row)


def get_user(conn, user_id):
    row = conn.execute(USER_SQL + " WHERE id = %s", (user_id,)).fetchone()
    if row is None:
        raise NotFoundError("User not found.")
    return _public(row)


# ---------------------------------------------------------------------------
# Role rules
# ---------------------------------------------------------------------------
def is_admin(user):
    return user["role"] == "admin"


def can_view_all_bookings(user):
    return user["role"] in ("staff", "admin")


def require_admin(user, action="do this"):
    if not is_admin(user):
        raise PermissionDeniedError(f"Only admins can {action}.")


def can_approve_bookings(user):
    """Only admins approve or reject pending bookings."""
    return is_admin(user)


def check_approve_booking(user):
    if not can_approve_bookings(user):
        raise PermissionDeniedError("Only admins can approve or reject bookings.")


def require_can_view_users(user):
    require_admin(user, "view the user list")


def check_delete_booking(user):
    """Permanent delete is admin-only; students and staff cancel instead."""
    if not is_admin(user):
        raise PermissionDeniedError(
            "Only admins can permanently delete bookings. Use `cancel` for your own bookings."
        )


def check_view_booking(user, booking):
    if not can_view_all_bookings(user) and booking["user_id"] != user["id"]:
        raise PermissionDeniedError("You can only view your own bookings.")


def check_change_booking(user, booking):
    """Update and cancel: admins can change any booking, everyone else only their own."""
    if not is_admin(user) and booking["user_id"] != user["id"]:
        raise PermissionDeniedError("You can only change your own bookings.")


def booking_owner(user, requested_user_id=None):
    """The user a new booking is for. Only admins can book for someone else."""
    if requested_user_id is None or requested_user_id == user["id"]:
        return user["id"]
    if not is_admin(user):
        raise PermissionDeniedError("You can only make bookings for yourself.")
    return requested_user_id


def bookings_filter_user(user, requested_user_id=None):
    """The user_id filter for listing bookings. Students always see only their own."""
    if can_view_all_bookings(user):
        return requested_user_id
    if requested_user_id not in (None, user["id"]):
        raise PermissionDeniedError("You can only view your own bookings.")
    return user["id"]
