"""One list of pages per role. An empty list means that role has no dashboard (use the CLI)."""
from src.dashboard.roles import admin, staff, student

ROLE_PAGES = {"admin": admin.PAGES, "staff": staff.PAGES, "student": student.PAGES}
