"""Fixed values the dashboard uses, all in one place so they're easy to find and change."""
from src.constants import CLOSING_HOUR, OPENING_HOUR, RESOURCE_TYPES

# Opening hours come from the main booking rules so the two can't drift apart
OPENING_HOUR = OPENING_HOUR          # 08:00
CLOSING_HOUR = CLOSING_HOUR          # 21:00
OPEN_HOURS_PER_DAY = CLOSING_HOUR - OPENING_HOUR   # 13
LATE_CANCEL_HOURS = 24               # a cancellation this close to the start is "late"
READING_WEEK = 6                     # week 6 of term; week 1 holds the earliest booking

# Resource types in the same order as the enum, plus the labels shown on screen
RESOURCE_TYPES = RESOURCE_TYPES
TYPE_LABELS = {
    "study_room": "Study room",
    "computer_lab": "Computer lab",
    "equipment": "Equipment",
    "support_session": "Support session",
    "group_space": "Group space",
}

# Messages shown to the user (the tests check these exact strings)
STUDENT_REFUSED = "Only staff and admins can view analytics."
BAD_LOGIN = "Invalid university ID/email or password."
BAD_RANGE = "The 'from' date must be on or before the 'to' date."
DB_UNAVAILABLE = "Cannot reach the database. Check that PostgreSQL is running and DATABASE_URL in .env is correct."

# Chart colours from the design
BLUE = "#257de0"
ORANGE = "#f47230"
LIGHT_BLUE = "#9dc8f7"
MUTED = "#5c5f6b"
ACCENT = "#ff4b4b"
HEAT_RAMP = ("#f4f8fe", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#1b64be", "#0e3d7e")
# Timeline bar and pop-up pill colours for each status: (fill, border, text)
STATUS_STYLE = {
    "completed": ("#257de0", "#257de0", "#ffffff"),
    "confirmed": ("#cce3fd", "#257de0", "#0e3d7e"),
    "pending": ("#fff3c4", "#c98a00", "#6b4a00"),
    "no_show": ("#fde3d6", "#f47230", "#8a3a10"),
}
STATUS_LABELS = {"completed": "Completed", "confirmed": "Confirmed", "pending": "Pending", "no_show": "No-show"}
