"""Parameterised read-only queries for the CLR Portal."""


def initials(name):
    """Return up to two uppercase initials from a person's full name."""
    words = (name or "").split()
    return (words[0][0] + words[-1][0]).upper() if words else "?"


def user_card(conn, user_id):
    """Fetch display profile details for the logged-in user (scoped by session user_id)."""
    return conn.execute(
        """
        SELECT u.id,
               u.university_id,
               u.full_name,
               u.email,
               u.role::text AS role,
               u.enrolled,
               d.code AS department_code,
               d.name AS department,
               c.code AS course_code,
               c.name AS course_name
        FROM users u
        JOIN departments d ON d.id = u.department_id
        LEFT JOIN courses c ON c.id = u.course_id
        WHERE u.id = %s
        """,
        (user_id,),
    ).fetchone()
