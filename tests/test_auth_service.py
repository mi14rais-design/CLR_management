"""Tests for src/services/auth_service.py: login and the role rules.

Role rules are plain functions of a user dict, so most tests need no database.
"""
import pytest
from werkzeug.security import generate_password_hash

from src.errors import AuthenticationError, NotFoundError, PermissionDeniedError
from src.services import auth_service as auth

STUDENT = {"id": 10, "role": "student"}
OTHER_STUDENT = {"id": 11, "role": "student"}
STAFF = {"id": 20, "role": "staff"}
ADMIN = {"id": 30, "role": "admin"}


def booking_of(user):
    return {"id": 99, "user_id": user["id"]}


# ---------------------------------------------------------------- login
@pytest.fixture
def with_password(conn, ids):
    """Give the TEST student the password 'Secret#1'."""
    conn.execute(
        "UPDATE users SET password_hash = %s WHERE id = %s",
        (generate_password_hash("Secret#1"), ids["student"]),
    )
    return ids


def test_login_with_university_id_or_email(conn, with_password):
    by_id = auth.authenticate(conn, "TEST-U1", "Secret#1")
    by_email = auth.authenticate(conn, "  Test.Student@test.invalid ", "Secret#1")
    assert by_id["id"] == by_email["id"] == with_password["student"]
    assert by_id["role"] == "student"
    assert "password_hash" not in by_id


@pytest.mark.parametrize("login, password", [
    ("TEST-U1", "wrong"),
    ("TEST-U1", ""),
    ("no-such-user", "Secret#1"),
])
def test_bad_login_gives_the_same_error(conn, with_password, login, password):
    with pytest.raises(AuthenticationError, match="Invalid university ID/email or password"):
        auth.authenticate(conn, login, password)


def test_get_user(conn, ids):
    assert auth.get_user(conn, ids["staff"])["role"] == "staff"
    with pytest.raises(NotFoundError):
        auth.get_user(conn, -1)


# ---------------------------------------------------------------- viewing
@pytest.mark.parametrize("user", [STUDENT, STAFF, ADMIN])
def test_everyone_can_view_their_own_booking(user):
    auth.check_view_booking(user, booking_of(user))


@pytest.mark.parametrize("user", [STAFF, ADMIN])
def test_staff_and_admin_can_view_anyones_booking(user):
    auth.check_view_booking(user, booking_of(STUDENT))


def test_student_cannot_view_another_students_booking():
    with pytest.raises(PermissionDeniedError):
        auth.check_view_booking(STUDENT, booking_of(OTHER_STUDENT))


def test_booking_list_filter():
    assert auth.bookings_filter_user(STUDENT) == STUDENT["id"]  # forced to own
    assert auth.bookings_filter_user(STUDENT, STUDENT["id"]) == STUDENT["id"]
    with pytest.raises(PermissionDeniedError):
        auth.bookings_filter_user(STUDENT, OTHER_STUDENT["id"])
    assert auth.bookings_filter_user(STAFF) is None  # all bookings
    assert auth.bookings_filter_user(STAFF, STUDENT["id"]) == STUDENT["id"]
    assert auth.bookings_filter_user(ADMIN) is None


def test_only_admin_can_view_users():
    auth.require_can_view_users(ADMIN)
    for user in (STUDENT, STAFF):
        with pytest.raises(PermissionDeniedError, match="Only admins can view the user list"):
            auth.require_can_view_users(user)


# ---------------------------------------------------------------- changing
@pytest.mark.parametrize("user", [STUDENT, STAFF, ADMIN])
def test_everyone_can_change_their_own_booking(user):
    auth.check_change_booking(user, booking_of(user))


@pytest.mark.parametrize("user, owner", [
    (STUDENT, OTHER_STUDENT),
    (STUDENT, STAFF),
    (STAFF, STUDENT),
    (STAFF, ADMIN),
])
def test_students_and_staff_cannot_change_others_bookings(user, owner):
    with pytest.raises(PermissionDeniedError, match="your own"):
        auth.check_change_booking(user, booking_of(owner))


@pytest.mark.parametrize("owner", [STUDENT, STAFF])
def test_admin_can_change_any_booking(owner):
    auth.check_change_booking(ADMIN, booking_of(owner))


# ---------------------------------------------------------------- creating
@pytest.mark.parametrize("user", [STUDENT, STAFF, ADMIN])
def test_new_booking_defaults_to_yourself(user):
    assert auth.booking_owner(user) == user["id"]
    assert auth.booking_owner(user, user["id"]) == user["id"]


@pytest.mark.parametrize("user", [STUDENT, STAFF])
def test_students_and_staff_cannot_book_for_others(user):
    with pytest.raises(PermissionDeniedError, match="yourself"):
        auth.booking_owner(user, OTHER_STUDENT["id"])


def test_admin_can_book_for_anyone():
    assert auth.booking_owner(ADMIN, STUDENT["id"]) == STUDENT["id"]


# ---------------------------------------------------------------- deleting
@pytest.mark.parametrize("user", [STUDENT, STAFF])
def test_students_and_staff_cannot_delete_even_their_own_bookings(user):
    with pytest.raises(PermissionDeniedError, match="Use `cancel`"):
        auth.check_delete_booking(user)
    auth.check_change_booking(user, booking_of(user))  # ...but they can cancel them


def test_admin_can_delete_bookings():
    auth.check_delete_booking(ADMIN)


# ---------------------------------------------------------------- approvals
@pytest.mark.parametrize("user", [STAFF, ADMIN])
def test_staff_and_admin_can_approve_bookings(user):
    assert auth.can_approve_bookings(user)
    auth.check_approve_booking(user)


def test_students_cannot_approve_bookings():
    assert not auth.can_approve_bookings(STUDENT)
    with pytest.raises(PermissionDeniedError, match="Only staff and admins can approve"):
        auth.check_approve_booking(STUDENT)


# ---------------------------------------------------------------- admin only
@pytest.mark.parametrize("user", [STUDENT, STAFF])
def test_admin_only_actions(user):
    with pytest.raises(PermissionDeniedError, match="Only admins"):
        auth.require_admin(user, "delete bookings")
    auth.require_admin(ADMIN)
