"""Shared constants: allowed values and business rules.

ROLES, RESOURCE_TYPES and BOOKING_STATUSES must match the ENUM types in
schema.sql (a test checks this). Change business rules here, in one place.
"""

ROLES = ("student", "staff", "admin")

# Roles that can open the analytics dashboard
DASHBOARD_ROLES = ("staff", "admin")

RESOURCE_TYPES = (
    "study_room",
    "computer_lab",
    "equipment",
    "support_session",
    "group_space",
)

BOOKING_STATUSES = ("pending", "confirmed", "cancelled", "completed", "no_show", "waitlisted")

# A waiting-list entry: a place in the queue for a slot someone else holds.
WAITLISTED = "waitlisted"

# These statuses do NOT occupy their time slot; every other status does
# (see the bookings_no_clash constraint in schema.sql).
NON_BLOCKING_STATUSES = ("cancelled", WAITLISTED)

# Statuses a booking can still be changed from (start, end, attendees).
OPEN_STATUSES = ("pending", "confirmed")

# Statuses a booking can be cancelled from (leaving the waiting list is a cancel).
CANCELLABLE_STATUSES = ("pending", "confirmed", WAITLISTED)

# Bookings that need admin approval start as 'pending': these resource
# types, when booked for a user with one of these roles.
APPROVAL_RESOURCE_TYPES = ("equipment",)
APPROVAL_ROLES = ("student",)

# ---------------------------------------------------------------------------
# Booking rules
# ---------------------------------------------------------------------------
OPENING_HOUR = 8         # resources open 08:00 ...
CLOSING_HOUR = 21        # ... and close 21:00
MAX_BOOKING_HOURS = 4    # longest single booking
MAX_REASON_LENGTH = 255  # matches VARCHAR(255) in schema.sql
