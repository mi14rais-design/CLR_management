"""Allowed values for the merged 'lookup' columns.

These must match the CHECK constraints in schema.sql. Forms and validation in
the Python code import them from here, so the lists live in one place.
"""

ROLES = ("student", "staff", "admin")

RESOURCE_TYPES = (
    "study_room",
    "computer_lab",
    "equipment",
    "support_session",
    "group_space",
)

BOOKING_STATUSES = ("pending", "confirmed", "cancelled", "completed", "no_show")

# Every status except 'cancelled' occupies its time slot (see the clash triggers).
FREES_SLOT_STATUS = "cancelled"
