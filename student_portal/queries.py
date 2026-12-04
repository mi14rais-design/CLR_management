"""Parameterised read-only queries for the CLR Portal.

All student-scoped queries require `user_id` from the authenticated session,
never from URL parameters or arbitrary page inputs. Admin student-management
queries enforce `src.services.auth_service.require_can_view_users` first.
"""
from src.services import auth_service
from student_portal.constants import LATE_CANCEL_HOURS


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


def student_bookings(
    conn,
    user_id,
    *,
    resource_type=None,
    status=None,
    date_from=None,
    date_to=None,
    search=None,
    limit=200,
):
    """Return bookings strictly belonging to `user_id` with optional filters."""
    term = (search or "").strip()
    like_term = f"%{term}%" if term else None
    return conn.execute(
        """
        SELECT b.id,
               b.user_id,
               b.resource_id,
               b.status::text AS status,
               b.start_at,
               b.end_at,
               b.reason,
               b.attendees,
               b.created_at,
               b.updated_at,
               r.name AS resource_name,
               r.resource_type::text AS resource_type,
               r.location AS resource_location,
               r.capacity AS resource_capacity,
               r.is_active AS resource_is_active,
               d.code AS department_code,
               d.name AS department_name,
               -- place in the queue (1 = next in line) for waiting-list entries
               CASE WHEN b.status = 'waitlisted' THEN (
                   SELECT COUNT(*) + 1 FROM bookings w
                   WHERE w.status = 'waitlisted' AND w.resource_id = b.resource_id
                     AND w.start_at < b.end_at AND b.start_at < w.end_at
                     AND (w.created_at, w.id) < (b.created_at, b.id)
               ) END AS waitlist_position
        FROM bookings b
        JOIN resources r ON r.id = b.resource_id
        JOIN departments d ON d.id = r.department_id
        WHERE b.user_id = %(user_id)s::int
          AND (%(resource_type)s::resource_type IS NULL OR r.resource_type = %(resource_type)s::resource_type)
          AND (%(status)s::booking_status IS NULL OR b.status = %(status)s::booking_status)
          AND (%(date_from)s::date IS NULL OR b.start_at >= %(date_from)s::date)
          AND (%(date_to)s::date IS NULL OR b.start_at < %(date_to)s::date + 1)
          AND (
              %(like_term)s::text IS NULL
              OR r.name ILIKE %(like_term)s
              OR COALESCE(r.location, '') ILIKE %(like_term)s
              OR COALESCE(b.reason, '') ILIKE %(like_term)s
          )
        ORDER BY b.start_at DESC, b.id DESC
        LIMIT %(limit)s
        """,
        {
            "user_id": user_id,
            "resource_type": resource_type,
            "status": status,
            "date_from": date_from,
            "date_to": date_to,
            "like_term": like_term,
            "limit": limit,
        },
    ).fetchall()


def search_students(conn, user, *, search=None, limit=100):
    """Search and list student accounts (admin-only per auth_service.require_can_view_users)."""
    auth_service.require_can_view_users(user)
    term = (search or "").strip()
    like_term = f"%{term}%" if term else None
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
        WHERE u.role = 'student'
          AND (
              %(like_term)s::text IS NULL
              OR u.university_id ILIKE %(like_term)s
              OR u.full_name ILIKE %(like_term)s
              OR u.email ILIKE %(like_term)s
              OR COALESCE(c.code, '') ILIKE %(like_term)s
              OR COALESCE(c.name, '') ILIKE %(like_term)s
          )
        ORDER BY u.full_name, u.university_id
        LIMIT %(limit)s
        """,
        {"like_term": like_term, "limit": limit},
    ).fetchall()


def admin_student_bookings(conn, user, student_id, **filters):
    """Return a student's bookings for an admin (enforces require_can_view_users)."""
    auth_service.require_can_view_users(user)
    return student_bookings(conn, student_id, **filters)


def student_activity_summary(conn, user_id):
    """Return personal booking totals, hours, and cancellations for `user_id` only."""
    row = conn.execute(
        """
        SELECT COUNT(*) AS total_made,
               COUNT(*) FILTER (WHERE b.status <> 'cancelled') AS active_bookings,
               COUNT(*) FILTER (WHERE b.status = 'cancelled') AS cancelled,
               COUNT(*) FILTER (
                   WHERE b.status = 'cancelled'
                     AND b.start_at - b.updated_at < make_interval(hours => %(late)s)
               ) AS late_cancelled,
               COUNT(*) FILTER (WHERE b.status = 'completed') AS completed,
               COUNT(*) FILTER (WHERE b.status = 'no_show') AS no_shows,
               COUNT(*) FILTER (WHERE b.status IN ('pending', 'confirmed')) AS upcoming,
               COALESCE(
                   SUM(EXTRACT(EPOCH FROM b.end_at - b.start_at) / 3600)
                   FILTER (WHERE b.status <> 'cancelled'),
                   0
               )::float AS hours_booked
        FROM bookings b
        WHERE b.user_id = %(user_id)s::int
          AND b.status <> 'waitlisted'  -- waiting-list entries are not bookings
        """,
        {"user_id": user_id, "late": LATE_CANCEL_HOURS},
    ).fetchone()
    return row


def student_activity_by_resource(conn, user_id):
    """Return non-cancelled booking counts and hours per resource for `user_id` only."""
    return conn.execute(
        """
        SELECT r.id AS resource_id,
               r.name AS resource_name,
               r.resource_type::text AS resource_type,
               COUNT(b.id) AS bookings,
               COALESCE(SUM(EXTRACT(EPOCH FROM b.end_at - b.start_at) / 3600), 0)::float AS hours
        FROM bookings b
        JOIN resources r ON r.id = b.resource_id
        WHERE b.user_id = %(user_id)s::int
          AND b.status NOT IN ('cancelled', 'waitlisted')
        GROUP BY r.id, r.name, r.resource_type
        ORDER BY bookings DESC, hours DESC, r.name
        """,
        {"user_id": user_id},
    ).fetchall()


def student_activity_weekly(conn, user_id):
    """Return weekly active vs cancelled booking counts for `user_id` only."""
    return conn.execute(
        """
        SELECT date_trunc('week', b.start_at)::date AS week_start,
               COUNT(*) FILTER (WHERE b.status <> 'cancelled') AS bookings,
               COUNT(*) FILTER (WHERE b.status = 'cancelled') AS cancelled
        FROM bookings b
        WHERE b.user_id = %(user_id)s::int
          AND b.status <> 'waitlisted'
        GROUP BY 1
        ORDER BY 1
        """,
        {"user_id": user_id},
    ).fetchall()
