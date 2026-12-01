"""Errors raised by the service layer.

Their messages are written for end users, so the web pages can show
str(error) directly (e.g. as a flash message).
"""


class ServiceError(Exception):
    """Base class for every expected, user-facing error."""


class ValidationError(ServiceError):
    """Input breaks a business rule (bad times, too many attendees, ...)."""


class NotFoundError(ServiceError):
    """The requested booking, resource or user does not exist."""


class AuthenticationError(ServiceError):
    """Wrong login details, or no valid login session."""


class PermissionDeniedError(ServiceError):
    """The logged-in user's role does not allow this action."""


class BookingClashError(ServiceError):
    """The resource is already booked for some or all of the requested time.

    `conflicts` holds the clashing bookings (id, start_at, end_at) so the page
    can show the user what is in the way.
    """

    def __init__(self, message, conflicts=()):
        super().__init__(message)
        self.conflicts = list(conflicts)
