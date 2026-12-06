"""Shared constants, colours, and user-facing messages for the CLR Portal."""
from src.constants import (
    BOOKING_STATUSES,
    CANCELLABLE_STATUSES,
    CLOSING_HOUR,
    MAX_BOOKING_HOURS,
    MAX_REASON_LENGTH,
    OPEN_STATUSES,
    OPENING_HOUR,
    RESOURCE_TYPES,
    WAITLISTED,
)

# Colours aligned with .streamlit/config.toml and src/dashboard/constants.py
BLUE = "#5b2d8e"
ORANGE = "#f47230"
MUTED = "#5e5368"
ACCENT = "#ff4b4b"
TEXT = "#2d1a3d"
BORDER = "#e7e0ef"

LATE_CANCEL_HOURS = 24  # matches src/dashboard/constants.py

ROLE_LABELS = {
    "student": "Student",
    "staff": "Staff",
    "admin": "Admin",
}

TYPE_LABELS = {
    "study_room": "Study room",
    "computer_lab": "Computer lab",
    "equipment": "Equipment",
    "support_session": "Support session",
    "group_space": "Group space",
}

STATUS_LABELS = {
    "pending": "Pending",
    "confirmed": "Confirmed",
    "cancelled": "Cancelled",
    "completed": "Completed",
    "no_show": "No-show",
    "waitlisted": "Waitlisted",
}

# Re-exported from src.constants so UI validation stays aligned with backend rules
BOOKING_STATUSES = BOOKING_STATUSES
OPEN_STATUSES = OPEN_STATUSES            # can be edited
CANCELLABLE_STATUSES = CANCELLABLE_STATUSES  # can be cancelled (incl. leaving a waiting list)
WAITLISTED = WAITLISTED
RESOURCE_TYPES = RESOURCE_TYPES
OPENING_HOUR = OPENING_HOUR
CLOSING_HOUR = CLOSING_HOUR
MAX_BOOKING_HOURS = MAX_BOOKING_HOURS
MAX_REASON_LENGTH = MAX_REASON_LENGTH

# User-facing messages (checked by tests)
BAD_LOGIN = "Invalid university ID/email or password."
EMPTY_LOGIN = "Please enter both your university ID/email and password."
DB_UNAVAILABLE = (
    "Cannot reach the database. Check that PostgreSQL is running and DATABASE_URL in .env is correct."
)
UNKNOWN_ROLE = "Your account role does not have access to this portal."
PENDING_APPROVAL_NOTE = (
    "Equipment bookings by students need approval: it shows as Pending until an admin "
    "confirms it, and the slot is held for you meanwhile."
)


def attendees_help(capacity=None):
    """Help text for an attendee box.

    The boxes deliberately have no min/max: when a typed number is out of range,
    Streamlit shows a warning but quietly keeps the last valid value, so the form
    would submit a number the user never chose. Instead the booking service checks
    1..capacity, the page shows its error, and nothing is booked.
    """
    if capacity is None:
        return "From 1 up to the resource's capacity."
    return f"From 1 up to {int(capacity)} (this resource's capacity)."


def status_text(booking):
    """Badge text: 'Waitlisted · #2 in queue' for waiting-list entries, else the status label."""
    label = STATUS_LABELS.get(booking["status"], booking["status"])
    if booking["status"] == "waitlisted" and booking.get("waitlist_position"):
        return f"{label} · #{booking['waitlist_position']} in queue"
    return label


def status_note(booking):
    """One line explaining a pending or waitlisted booking (empty for other statuses)."""
    if booking["status"] == "pending":
        return "Waiting for admin approval. The slot is held meanwhile."
    if booking["status"] == "waitlisted":
        return "On the waiting list: it becomes a booking automatically if the slot frees up."
    return ""
EDIT_RULE_NOTE = (
    "Resource and reason cannot be changed after a booking is created "
    "(cancel and make a new booking to change them)."
)
