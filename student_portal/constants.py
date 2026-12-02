"""Shared constants, colours, and user-facing messages for the CLR Portal."""

# Colours aligned with .streamlit/config.toml and src/dashboard/constants.py
BLUE = "#257de0"
ORANGE = "#f47230"
MUTED = "#5c5f6b"
ACCENT = "#ff4b4b"
TEXT = "#31333f"
BORDER = "#e6e9ef"

ROLE_LABELS = {
    "student": "Student",
    "staff": "Staff",
    "admin": "Admin",
}

# User-facing messages (checked by tests)
BAD_LOGIN = "Invalid university ID/email or password."
EMPTY_LOGIN = "Please enter both your university ID/email and password."
DB_UNAVAILABLE = (
    "Cannot reach the database. Check that PostgreSQL is running and DATABASE_URL in .env is correct."
)
UNKNOWN_ROLE = "Your account role does not have access to this portal."
