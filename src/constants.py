"""Shared constants: allowed values and business rules.

ROLES, RESOURCE_TYPES and BOOKING_STATUSES must match the ENUM types in
schema.sql (a test checks this). Change business rules here, in one place.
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

# Every status except 'cancelled' occupies its time slot (see the clash constraint).
FREES_SLOT_STATUS = "cancelled"

# Statuses a booking can still be changed or cancelled from.
OPEN_STATUSES = ("pending", "confirmed")

# ---------------------------------------------------------------------------
# Booking rules
# ---------------------------------------------------------------------------
OPENING_HOUR = 8         # resources open 08:00 ...
CLOSING_HOUR = 21        # ... and close 21:00
MAX_BOOKING_HOURS = 4    # longest single booking
MAX_REASON_LENGTH = 255  # matches VARCHAR(255) in schema.sql
