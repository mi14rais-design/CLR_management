"""Role-to-page routing map for the CLR Portal."""
from student_portal.roles import admin, staff, student

ROLE_PAGES = {
    "student": student.PAGES,
    "staff": staff.PAGES,
    "admin": admin.PAGES,
}
