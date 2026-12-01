"""All the SQL behind the analytics dashboard.

Every function takes an open connection (rows as dicts) plus the date range
and returns plain Python data. Nothing here writes to the database and nothing
here draws: the page files only lay out what these functions return.

Rules shared by every figure (see constants.py):
- a "booking" is any row that is not cancelled; no-shows count as bookings
- a "finished" booking is completed or no_show
- a booking belongs to the day and hour it starts in
- the date range is inclusive at both ends, on the day a booking starts
"""
from datetime import date, timedelta

from src.dashboard.constants import (
    BAD_RANGE, CLOSING_HOUR, LATE_CANCEL_HOURS, OPEN_HOURS_PER_DAY, OPENING_HOUR, READING_WEEK, RESOURCE_TYPES,
)

EXPORT_COLUMNS = ("booking ID", "resource", "resource type", "start", "end", "status",
                  "attendees", "course or role")

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# The date filter used by every ranged query: start_at in [from, to + 1 day)
RANGE = "b.start_at >= %(d_from)s::date AND b.start_at < %(d_to)s::date + 1"

# Booked hours of one booking, as a number of hours
HOURS = "EXTRACT(EPOCH FROM b.end_at - b.start_at) / 3600"


# Raise a clear error when the range runs backwards.
def check_range(d_from, d_to):
    if d_from > d_to:
        raise ValueError(BAD_RANGE)


# Check the range and build the query parameters for it.
def _params(d_from, d_to, **extra):
    check_range(d_from, d_to)
    return {"d_from": d_from, "d_to": d_to, **extra}


# A percentage, or None when the denominator is 0 (shown as n/a).
def _rate(part, whole):
    return part / whole * 100 if whole else None


# Number of days in the range, both ends included, weekends included.
def days_in_range(d_from, d_to):
    return (d_to - d_from).days + 1


# The first and last day with a (non-cancelled) booking, or None when there are none.
def default_range(conn):
    row = conn.execute(
        "SELECT min(start_at)::date AS first, max(start_at)::date AS last FROM bookings WHERE status <> 'cancelled'"
    ).fetchone()
    return None if row["first"] is None else (row["first"], row["last"])


# Headline figures for the Overview cards.
def headline(conn, d_from, d_to):
    row = conn.execute(
        f"""
        SELECT COUNT(*)                                              AS made,
               COUNT(*) FILTER (WHERE status <> 'cancelled')         AS bookings,
               COUNT(*) FILTER (WHERE status = 'cancelled')          AS cancelled,
               COUNT(*) FILTER (WHERE status = 'cancelled'
                                AND start_at - updated_at < make_interval(hours => %(late)s)) AS late_cancelled,
               COUNT(*) FILTER (WHERE status = 'no_show')            AS no_shows,
               COUNT(*) FILTER (WHERE status IN ('completed', 'no_show')) AS finished,
               COALESCE(SUM({HOURS}) FILTER (WHERE status <> 'cancelled'), 0)::float AS hours,
               COUNT(DISTINCT user_id) FILTER (WHERE status <> 'cancelled') AS users,
               (SELECT COUNT(*) FROM resources)                      AS resources
        FROM bookings b
        WHERE {RANGE}
        """,
        _params(d_from, d_to, late=LATE_CANCEL_HOURS),
    ).fetchone()
    # Add the two rates, which can be n/a when nothing was made or finished
    row["cancellation_rate"] = _rate(row["cancelled"], row["made"])
    row["no_show_rate"] = _rate(row["no_shows"], row["finished"])
    return row


# One row per resource (bookings or not) with its counts, hours and rates.
def resource_stats(conn, d_from, d_to):
    rows = conn.execute(
        f"""
        SELECT r.id, r.name, r.resource_type::text AS resource_type, r.capacity, r.location,
               r.is_active, d.code AS dept,
               COUNT(b.id) FILTER (WHERE b.status <> 'cancelled')             AS bookings,
               COUNT(b.id) FILTER (WHERE b.status = 'cancelled')              AS cancelled,
               COUNT(b.id) FILTER (WHERE b.status = 'no_show')                AS no_shows,
               COUNT(b.id) FILTER (WHERE b.status IN ('completed', 'no_show')) AS finished,
               COALESCE(SUM({HOURS}) FILTER (WHERE b.status <> 'cancelled'), 0)::float AS hours,
               COALESCE(SUM({HOURS}) FILTER (WHERE b.status = 'no_show'), 0)::float  AS no_show_hours,
               COALESCE(AVG(b.attendees) FILTER (WHERE b.status <> 'cancelled'), 0)::float AS avg_group
        FROM resources r
        JOIN departments d ON d.id = r.department_id
        LEFT JOIN bookings b ON b.resource_id = r.id AND {RANGE}   -- filter in the JOIN keeps empty resources
        GROUP BY r.id, d.code
        ORDER BY r.name
        """,
        _params(d_from, d_to),
    ).fetchall()
    # Hours the resource was open in the range: every day, 08:00 to 21:00
    open_hours = days_in_range(d_from, d_to) * OPEN_HOURS_PER_DAY
    for r in rows:
        r["utilisation"] = r["hours"] / open_hours * 100
        r["no_show_rate"] = _rate(r["no_shows"], r["finished"])
        r["seats_filled"] = r["avg_group"] / r["capacity"] * 100
    return rows


# The top resources by bookings (retired ones included); ties by hours, then name.
def most_booked(stats, limit=8):
    ranked = sorted(stats, key=lambda r: (-r["bookings"], -r["hours"], r["name"]))
    return ranked[:limit]


# Active resources for the utilisation table: the 6 highest, then the 2 lowest.
def utilisation_rows(stats, top=6, bottom=2):
    active = sorted((r for r in stats if r["is_active"]), key=lambda r: (-r["utilisation"], r["name"]))
    if len(active) <= top + bottom:
        return active
    return active[:top] + active[-bottom:]


# Active resources for the buttons, in resource_type enum order, then by name.
def button_resources(stats):
    active = [r for r in stats if r["is_active"]]
    return sorted(active, key=lambda r: (RESOURCE_TYPES.index(r["resource_type"]), r["name"]))


# The resource selected when the Resources page opens: the most booked active one.
def default_resource(stats):
    active = [r for r in stats if r["is_active"]]
    return most_booked(active, limit=1)[0] if active else None


# Bookings and cancellations per Monday-start week, with empty weeks filled in as 0.
def weekly_trend(conn, d_from, d_to, resource_id=None):
    rows = conn.execute(
        f"""
        SELECT date_trunc('week', b.start_at)::date AS week_start,
               COUNT(*) FILTER (WHERE b.status <> 'cancelled') AS bookings,
               COUNT(*) FILTER (WHERE b.status = 'cancelled')  AS cancelled
        FROM bookings b
        WHERE {RANGE}
          AND (%(resource_id)s::int IS NULL OR b.resource_id = %(resource_id)s::int)
        GROUP BY 1
        ORDER BY 1
        """,
        _params(d_from, d_to, resource_id=resource_id),
    ).fetchall()
    found = {r["week_start"]: r for r in rows}
    # Walk every Monday from the week holding d_from to the week holding d_to
    week = d_from - timedelta(days=d_from.weekday())
    weeks = []
    while week <= d_to:
        weeks.append(found.get(week, {"week_start": week, "bookings": 0, "cancelled": 0}))
        week += timedelta(weeks=1)
    return weeks


# Monday of the reading week: week READING_WEEK, counting the earliest (non-cancelled) booking's week as 1.
def reading_week_start(conn):
    first = conn.execute(
        "SELECT date_trunc('week', min(start_at))::date AS w FROM bookings WHERE status <> 'cancelled'"
    ).fetchone()["w"]
    return None if first is None else first + timedelta(weeks=READING_WEEK - 1)


# Bookings by weekday (rows Mon..Sun) and start hour (columns 08..20), zeros filled in.
def heatmap(conn, d_from, d_to):
    rows = conn.execute(
        f"""
        SELECT EXTRACT(ISODOW FROM b.start_at)::int AS dow,
               EXTRACT(HOUR FROM b.start_at)::int   AS hour,
               COUNT(*) AS bookings
        FROM bookings b
        WHERE b.status <> 'cancelled' AND {RANGE}
          -- only opening hours have a column; anything else (bad data) is left out
          AND EXTRACT(HOUR FROM b.start_at) >= %(open)s AND EXTRACT(HOUR FROM b.start_at) < %(close)s
        GROUP BY 1, 2
        """,
        _params(d_from, d_to, open=OPENING_HOUR, close=CLOSING_HOUR),
    ).fetchall()
    grid = [[0] * OPEN_HOURS_PER_DAY for _ in DAY_NAMES]
    for r in rows:
        grid[r["dow"] - 1][r["hour"] - OPENING_HOUR] = r["bookings"]
    return grid


# The busiest cell of the heatmap as (count, day name, hour), or None if all zero.
def heatmap_peak(grid):
    best = None
    for d, row in enumerate(grid):          # rows and columns run earliest first,
        for h, value in enumerate(row):     # so ">" keeps the earliest on a tie
            if value and (best is None or value > best[0]):
                best = (value, DAY_NAMES[d], OPENING_HOUR + h)
    return best


# Busiest weekday and busiest start hour, counted separately: ("Tue", 12), or None.
def busiest_slot(conn, d_from, d_to, resource_id=None):
    rows = conn.execute(
        f"""
        SELECT EXTRACT(ISODOW FROM b.start_at)::int AS dow,
               EXTRACT(HOUR FROM b.start_at)::int   AS hour
        FROM bookings b
        WHERE b.status <> 'cancelled' AND {RANGE}
          AND (%(resource_id)s::int IS NULL OR b.resource_id = %(resource_id)s::int)
        """,
        _params(d_from, d_to, resource_id=resource_id),
    ).fetchall()
    if not rows:
        return None
    # Count each weekday and each hour on its own
    days, hours = {}, {}
    for r in rows:
        days[r["dow"]] = days.get(r["dow"], 0) + 1
        hours[r["hour"]] = hours.get(r["hour"], 0) + 1
    # Highest count wins; on a tie the smaller (earlier) weekday or hour wins
    day = min(days, key=lambda d: (-days[d], d))
    hour = min(hours, key=lambda h: (-hours[h], h))
    return DAY_NAMES[day - 1], hour


# Student bookings per student for each course, highest first, plus the overall average.
def course_fairness(conn, d_from, d_to):
    rows = conn.execute(
        f"""
        WITH students AS (SELECT course_id, COUNT(*) AS students
                          FROM users WHERE role = 'student' GROUP BY course_id)
        SELECT c.code, COALESCE(s.students, 0) AS students, COUNT(b.id) AS bookings
        FROM courses c
        LEFT JOIN students s ON s.course_id = c.id
        LEFT JOIN users u    ON u.course_id = c.id AND u.role = 'student'
        LEFT JOIN bookings b ON b.user_id = u.id AND b.status <> 'cancelled' AND {RANGE}
        GROUP BY c.id, s.students
        """,
        _params(d_from, d_to),
    ).fetchall()
    for r in rows:
        r["per_student"] = r["bookings"] / r["students"] if r["students"] else 0
    rows.sort(key=lambda r: (-r["per_student"], r["code"]))
    # Average over all students, not an average of the course averages
    students = sum(r["students"] for r in rows)
    average = sum(r["bookings"] for r in rows) / students if students else 0
    return rows, average


# The non-cancelled bookings of one resource on one day, earliest first, with who booked.
def day_timeline(conn, resource_id, day):
    return conn.execute(
        """
        SELECT b.start_at, b.end_at, b.status::text AS status, b.attendees, b.reason,
               u.full_name, COALESCE(c.code, INITCAP(u.role::text)) AS group_label
        FROM bookings b
        JOIN users u ON u.id = b.user_id
        LEFT JOIN courses c ON c.id = u.course_id
        WHERE b.resource_id = %(resource_id)s
          AND b.start_at::date = %(day)s
          AND b.status <> 'cancelled'
        ORDER BY b.start_at
        """,
        {"resource_id": resource_id, "day": day},
    ).fetchall()


# Every booking row in the range (cancelled included) for the CSV download, without names.
def bookings_export(conn, d_from, d_to):
    return conn.execute(
        f"""
        SELECT b.id AS "booking ID", r.name AS "resource", r.resource_type::text AS "resource type",
               b.start_at AS "start", b.end_at AS "end", b.status::text AS "status",
               b.attendees AS "attendees", COALESCE(c.code, INITCAP(u.role::text)) AS "course or role"
        FROM bookings b
        JOIN resources r ON r.id = b.resource_id
        JOIN users u ON u.id = b.user_id
        LEFT JOIN courses c ON c.id = u.course_id
        WHERE {RANGE}
        ORDER BY b.start_at, b.id
        """,
        _params(d_from, d_to),
    ).fetchall()


# Name, role and department name for the sidebar user card.
def user_card(conn, user_id):
    return conn.execute(
        """
        SELECT u.full_name, u.role::text AS role, d.name AS department
        FROM users u JOIN departments d ON d.id = u.department_id
        WHERE u.id = %s
        """,
        (user_id,),
    ).fetchone()
