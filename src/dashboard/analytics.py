"""All the SQL for the analytics dashboard lives in this file.

Each function takes an open database connection (rows come back as dicts) and
usually a date range, and returns plain Python data: numbers, lists, dicts.
Nothing here writes to the database or draws anything; the page files take
what comes back and lay it out.

Rules every figure follows, so the numbers agree across both pages:
- a "booking" is any row that isn't cancelled (no-shows still count, the slot was held)
- waiting-list entries (status 'waitlisted') are requests, not bookings, so every
  query leaves them out: RANGE below does it for the date-range queries
- a "finished" booking is one that's completed or a no-show
- a booking belongs to the day and hour it starts in
- the date range includes both end dates and is based on the day a booking starts
"""
from datetime import date, timedelta

from src.dashboard.constants import (
    BAD_RANGE, CLOSING_HOUR, LATE_CANCEL_HOURS, OPEN_HOURS_PER_DAY, OPENING_HOUR, READING_WEEK, RESOURCE_TYPES,
)

# Column headings for the CSV download (no names on purpose)
EXPORT_COLUMNS = ("booking ID", "resource", "resource type", "start", "end", "status",
                  "attendees", "course or role")

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# The date filter dropped into every query that uses the sidebar dates.
# "< to + 1" rather than "<= to" so the whole of the last day is included.
# It also drops waiting-list entries, which never count as bookings.
RANGE = ("b.start_at >= %(d_from)s::date AND b.start_at < %(d_to)s::date + 1"
         " AND b.status <> 'waitlisted'")

# Length of one booking in hours (EPOCH gives seconds, so divide by 3600)
HOURS = "EXTRACT(EPOCH FROM b.end_at - b.start_at) / 3600"


# Stops a backwards date range with a readable message instead of silently returning nothing.
def check_range(d_from, d_to):
    if d_from > d_to:
        raise ValueError(BAD_RANGE)


# Checks the range and builds the parameters dict for a query.
# Any extra named values (like resource_id) get added to the same dict.
def _params(d_from, d_to, **extra):
    check_range(d_from, d_to)
    return {"d_from": d_from, "d_to": d_to, **extra}


# Works out a percentage. Returns None when there's nothing to divide by,
# which the page shows as "n/a" rather than crashing or showing 0%.
def _rate(part, whole):
    return part / whole * 100 if whole else None


# How many days the range covers, counting both ends and including weekends.
def days_in_range(d_from, d_to):
    return (d_to - d_from).days + 1


# The first and last day that have a real (non-cancelled) booking. This is the
# default date range in the sidebar. Returns None if there are no bookings at all.
def default_range(conn):
    row = conn.execute(
        "SELECT min(start_at)::date AS first, max(start_at)::date AS last FROM bookings WHERE status NOT IN ('cancelled', 'waitlisted')"
    ).fetchone()
    return None if row["first"] is None else (row["first"], row["last"])


# All the numbers for the five cards at the top of the Overview page, in one query.
def headline(conn, d_from, d_to):
    # FILTER lets one pass over the table count several different things at once.
    # A cancellation is "late" if it happened less than 24 hours before the start
    # (updated_at on a cancelled row is when it was cancelled).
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
    # The two rates are worked out here so an empty range gives n/a, not a divide-by-zero
    row["cancellation_rate"] = _rate(row["cancelled"], row["made"])
    row["no_show_rate"] = _rate(row["no_shows"], row["finished"])
    return row


# One row per resource with its counts, hours, utilisation and rates. Used for
# "Most booked", the utilisation table, the resource buttons and the room stats.
def resource_stats(conn, d_from, d_to):
    # The date filter sits in the LEFT JOIN rather than the WHERE clause. If it
    # were in WHERE, resources with no bookings in the range would vanish.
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
        LEFT JOIN bookings b ON b.resource_id = r.id AND {RANGE}
        GROUP BY r.id, d.code
        ORDER BY r.name
        """,
        _params(d_from, d_to),
    ).fetchall()

    # Every resource is open 13 hours a day, every day in the range (weekends too)
    open_hours = days_in_range(d_from, d_to) * OPEN_HOURS_PER_DAY
    for r in rows:
        # Share of the opening hours that were booked
        r["utilisation"] = r["hours"] / open_hours * 100
        r["no_show_rate"] = _rate(r["no_shows"], r["finished"])
        # How full the room was on average (capacity is always at least 1 in the schema)
        r["seats_filled"] = r["avg_group"] / r["capacity"] * 100
    return rows


# Top resources by number of bookings. Retired ones are included here.
# Ties are broken by hours booked, then alphabetically.
def most_booked(stats, limit=8):
    ranked = sorted(stats, key=lambda r: (-r["bookings"], -r["hours"], r["name"]))
    return ranked[:limit]


# Rows for the utilisation table: active resources only, the 6 busiest then
# the 2 quietest, so you can see both ends at a glance.
def utilisation_rows(stats, top=6, bottom=2):
    active = sorted((r for r in stats if r["is_active"]), key=lambda r: (-r["utilisation"], r["name"]))
    # Small sites with 8 or fewer resources just show them all
    if len(active) <= top + bottom:
        return active
    return active[:top] + active[-bottom:]


# Resources for the button grid: active ones, grouped by type (in the order the
# enum lists them) and then alphabetical within each type.
def button_resources(stats):
    active = [r for r in stats if r["is_active"]]
    return sorted(active, key=lambda r: (RESOURCE_TYPES.index(r["resource_type"]), r["name"]))


# Which resource is picked when the Resources page first opens: the most booked active one.
def default_resource(stats):
    active = [r for r in stats if r["is_active"]]
    return most_booked(active, limit=1)[0] if active else None


# Bookings and cancellations for each week (weeks start on Monday). Pass a
# resource_id to get one resource's weeks instead of everything.
def weekly_trend(conn, d_from, d_to, resource_id=None):
    # date_trunc('week') rounds a date down to its Monday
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

    # A quiet week has no rows at all, so step through every Monday in the
    # range and fill any gaps with zeros. That way the chart has no holes.
    found = {r["week_start"]: r for r in rows}
    week = d_from - timedelta(days=d_from.weekday())   # Monday of the first week
    weeks = []
    while week <= d_to:
        weeks.append(found.get(week, {"week_start": week, "bookings": 0, "cancelled": 0}))
        week += timedelta(weeks=1)
    return weeks


# Monday of reading week. Week 1 of term is the week with the earliest real
# booking, so reading week (week 6) starts five weeks after that.
def reading_week_start(conn):
    first = conn.execute(
        "SELECT date_trunc('week', min(start_at))::date AS w FROM bookings WHERE status NOT IN ('cancelled', 'waitlisted')"
    ).fetchone()["w"]
    return None if first is None else first + timedelta(weeks=READING_WEEK - 1)


# Data for the "Peak booking times" heatmap: a 7 x 13 grid of booking counts,
# rows Monday to Sunday and columns for start hours 08 to 20.
def heatmap(conn, d_from, d_to):
    # ISODOW gives Monday = 1 ... Sunday = 7. The hour check is a safety net:
    # bookings should always start in opening hours, but if a bad row slipped
    # in it would otherwise land in the wrong column or crash the page.
    rows = conn.execute(
        f"""
        SELECT EXTRACT(ISODOW FROM b.start_at)::int AS dow,
               EXTRACT(HOUR FROM b.start_at)::int   AS hour,
               COUNT(*) AS bookings
        FROM bookings b
        WHERE b.status <> 'cancelled' AND {RANGE}
          AND EXTRACT(HOUR FROM b.start_at) >= %(open)s AND EXTRACT(HOUR FROM b.start_at) < %(close)s
        GROUP BY 1, 2
        """,
        _params(d_from, d_to, open=OPENING_HOUR, close=CLOSING_HOUR),
    ).fetchall()

    # Start with an all-zero grid and fill in the cells that have bookings
    grid = [[0] * OPEN_HOURS_PER_DAY for _ in DAY_NAMES]
    for r in rows:
        grid[r["dow"] - 1][r["hour"] - OPENING_HOUR] = r["bookings"]
    return grid


# Finds the busiest heatmap cell, returned as (count, day name, hour).
# Returns None when every cell is zero.
def heatmap_peak(grid):
    best = None
    # Going through days and hours in order and only replacing on a strictly
    # bigger value means the earliest cell wins if there's a tie
    for d, row in enumerate(grid):
        for h, value in enumerate(row):
            if value and (best is None or value > best[0]):
                best = (value, DAY_NAMES[d], OPENING_HOUR + h)
    return best


# The "Busiest slot" card: the most popular weekday and the most popular start
# hour, worked out separately (as the spec asks), e.g. ("Tue", 12). None if no bookings.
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

    # Tally up weekdays and hours separately
    days, hours = {}, {}
    for r in rows:
        days[r["dow"]] = days.get(r["dow"], 0) + 1
        hours[r["hour"]] = hours.get(r["hour"], 0) + 1

    # Biggest count wins. Sorting on (-count, value) means that on a tie the
    # earlier weekday or hour comes out on top.
    day = min(days, key=lambda d: (-days[d], d))
    hour = min(hours, key=lambda h: (-hours[h], h))
    return DAY_NAMES[day - 1], hour


# Course fairness: how many bookings each course's students made per student,
# sorted highest first, plus the average across every student.
def course_fairness(conn, d_from, d_to):
    # Students are counted in their own sub-query first. Doing it in the main
    # join would count each student once per booking and inflate the numbers.
    # Every student counts, enrolled or not.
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

    # Bookings per student for each course (0 for a course with no students)
    for r in rows:
        r["per_student"] = r["bookings"] / r["students"] if r["students"] else 0
    rows.sort(key=lambda r: (-r["per_student"], r["code"]))

    # The average is all student bookings / all students. Averaging the course
    # figures instead would let a tiny course count as much as a big one.
    students = sum(r["students"] for r in rows)
    average = sum(r["bookings"] for r in rows) / students if students else 0
    return rows, average


# Bookings for one resource on one day, for the timeline. This is the only
# query that returns people's names, and only staff/admins can see the page.
def day_timeline(conn, resource_id, day):
    # Students show their course code, staff/admins show their role ("Staff")
    return conn.execute(
        """
        SELECT b.start_at, b.end_at, b.status::text AS status, b.attendees, b.reason,
               u.full_name, COALESCE(c.code, INITCAP(u.role::text)) AS group_label
        FROM bookings b
        JOIN users u ON u.id = b.user_id
        LEFT JOIN courses c ON c.id = u.course_id
        WHERE b.resource_id = %(resource_id)s
          AND b.start_at::date = %(day)s
          AND b.status NOT IN ('cancelled', 'waitlisted')
        ORDER BY b.start_at
        """,
        {"resource_id": resource_id, "day": day},
    ).fetchall()


# Rows for the CSV download: every booking in the range, cancelled ones too
# (there's a status column), but deliberately no names.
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


# Name, role and department for the little user card at the top of the sidebar.
def user_card(conn, user_id):
    return conn.execute(
        """
        SELECT u.full_name, u.role::text AS role, d.name AS department
        FROM users u JOIN departments d ON d.id = u.department_id
        WHERE u.id = %s
        """,
        (user_id,),
    ).fetchone()
