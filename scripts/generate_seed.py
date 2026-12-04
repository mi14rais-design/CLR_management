"""Generate src/seed.sql: synthetic sample data for the CLR booking system.

All people and bookings are fictional. A fixed random seed makes the output
identical every time, so the whole team demos with the same numbers.

Run from the project folder, then load it with `python -m src.cli seed-db --yes`:
    python scripts/generate_seed.py                    # dates based on today
    python scripts/generate_seed.py --today 2026-12-08 # dates based on a chosen day

Dates are dynamic: the 10-week term is placed so that the chosen day (today
by default) falls in week 9. Weeks 1-8 are history (completed, cancelled,
no-show) and the end-of-term pressure period lies just ahead (confirmed,
pending, plus a few waiting lists for the busiest slots). Regenerate shortly before a demo so the data looks current.
The same day always produces the same file.

What the data is designed to show (assessment scenario):
  * every role, resource type and booking status
  * most-booked and underused resources (incl. one with zero bookings)
  * overbooked resources: Study Room A is almost full at peak times
  * busiest days (Tue-Thu) and times (11:00-15:00)
  * cancellations and no-shows
  * waiting lists ('waitlisted') for upcoming peak slots in the main study rooms
  * the approval rule: upcoming students' equipment bookings are 'pending'
    (waiting for an admin); every other upcoming booking is 'confirmed'
  * trends over Term 1: quiet start, reading-week dip (week 6),
    pressure period in weeks 8-10 before assessment deadlines
  * fairness across courses: booking rates differ by course
  * inactive (retired) resource and inactive (withdrawn) student
"""
import argparse
import random
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so the approval rule comes from the app itself
from src.services.booking_service import needs_approval  # noqa: E402

RNG = random.Random(2026)
OUTPUT = ROOT / "src" / "seed.sql"

# Every demo account uses the password Demo@2026 (werkzeug scrypt hash).
PASSWORD_HASH = (
    "scrypt:32768:8:1$zNZQCcdaE1wEVZ9Q$794f37b009a210e909a3da75fc0d7dc3e4bee0aad87767dd60abbc6d81"
    "185cedaa460c0ae703b79359a8db1f57f5fca7b54e21c945616f38ed0bf9064d5087bd"
)

WEEKS = 10
CURRENT_WEEK = 9  # the generation day falls in this week of the term
DEMO_HOUR = 9     # bookings that end before this hour on that day are "past"


def term_dates(today):
    """Return (term_start, now) for a given day.

    term_start is the Monday of week 1, chosen so `today` lands in CURRENT_WEEK.
    now is 09:00 on `today`; bookings ending before it count as past.
    """
    this_monday = today - timedelta(days=today.weekday())
    term_start = this_monday - timedelta(weeks=CURRENT_WEEK - 1)
    now = datetime.combine(today, time(DEMO_HOUR, 0))
    return term_start, now

# ---------------------------------------------------------------------------
# Reference data (ids follow insertion order because seed.sql restarts them)
# ---------------------------------------------------------------------------
DEPARTMENTS = [  # id: code, name
    ("WMG", "WMG"),
    ("CS", "Computer Science"),
    ("LIB", "Library and Learning Resources"),
    ("ENG", "School of Engineering"),
    ("WBS", "Business School"),
]

COURSES = [  # (code, name, department_id, booking activity weight)
    ("MSC-AAI", "MSc Applied Artificial Intelligence", 1, 1.3),
    ("MSC-CYB", "MSc Cyber Security Management", 1, 1.0),
    ("BSC-CS", "BSc Computer Science", 2, 1.2),
    ("BSC-DS", "BSc Data Science", 2, 1.1),
    ("MENG-ME", "MEng Mechanical Engineering", 4, 0.35),  # low use: a fairness question
    ("MSC-BA", "MSc Business Analytics", 5, 0.8),
]

FIRST = ["Aisha", "Ben", "Chloe", "Daniel", "Ella", "Farhan", "Grace", "Hassan", "Isla", "James",
         "Kiran", "Lucy", "Mohammed", "Nadia", "Oliver", "Priya", "Quinn", "Rosa", "Samuel", "Tara",
         "Usman", "Valentina", "Wei", "Xavier", "Yasmin", "Zain", "Amara", "Leo", "Mei", "Noah",
         "Olga", "Ravi", "Sofia", "Tom", "Uma", "Victor"]
LAST = ["Ahmed", "Brown", "Chen", "Davies", "Evans", "Fernandes", "Green", "Hughes", "Iqbal", "Jones",
        "Khan", "Lewis", "Martin", "Nowak", "Okafor", "Patel", "Quinn", "Roberts", "Singh", "Taylor",
        "Usman", "Vieira", "Wilson", "Xu", "Young", "Zhang", "Adeyemi", "Lopez", "Murphy", "Novak",
        "Owens", "Rahman", "Silva", "Thomas", "Ueda", "Walker"]

STAFF = [  # (university_id, name, role, department_id)
    ("s1000001", "Alex Morgan", "admin", 3),
    ("s1000002", "Jordan Ellis", "staff", 3),   # Learning Resources Manager
    ("s1000003", "Sam Okoro", "staff", 3),      # Student Services Representative
    ("s1000004", "Dr Priya Nair", "staff", 1),  # module tutor, books group spaces
]

# (name, type, department_id, location, capacity, active, demand weight, duration hours)
RESOURCES = [
    ("Study Room A", "study_room", 3, "Library, Floor 2", 6, True, 11.0, (1, 3)),
    ("Study Room B", "study_room", 3, "Library, Floor 2", 6, True, 8.0, (1, 3)),
    ("Study Room C", "study_room", 3, "Library, Floor 3", 4, True, 4.5, (1, 2)),
    ("Quiet Pod 1", "study_room", 3, "Library, Floor 1", 1, True, 3.5, (1, 3)),
    ("Computer Lab 1", "computer_lab", 2, "CS Building, Room 0.05", 30, True, 4.0, (1, 3)),
    ("GPU Lab", "computer_lab", 1, "IMC, Room 2.10", 20, True, 5.0, (2, 4)),
    ("Laptop Loan Kit", "equipment", 3, "Library Help Desk", 1, True, 6.0, (2, 4)),
    ("VR Headset Set", "equipment", 1, "IMC Digital Lab", 4, True, 0.5, (1, 2)),  # underused
    ("3D Printer", "equipment", 4, "Engineering Workshop", 1, True, 1.2, (2, 4)),
    ("Academic Writing Support", "support_session", 3, "Library, Room 1.12", 1, True, 3.5, (0.5, 1)),
    ("Maths and Stats Support", "support_session", 2, "CS Building, Room 1.01", 1, True, 3.5, (0.5, 1)),
    ("Collaboration Hub", "group_space", 1, "IMC, Ground Floor", 12, True, 4.5, (1, 2)),
    ("Seminar Pod B", "group_space", 5, "WBS, Floor 3", 8, True, 0.0, (1, 2)),  # zero bookings
    ("Old Media Room", "study_room", 4, "Engineering, Basement", 4, False, 0.0, (1, 2)),  # retired
]

REASONS = {
    "study_room": ["Group project meeting", "Exam revision", "Dissertation writing",
                   "Presentation rehearsal", "Coursework planning", "Independent study"],
    "computer_lab": ["Programming coursework", "Data analysis", "Simulation runs",
                     "Model training", "Lab exercise catch-up"],
    "equipment": ["Coursework project", "Prototype build", "Data collection",
                  "Recording a presentation"],
    "support_session": ["Essay structure feedback", "Statistics help", "Referencing advice",
                        "Assignment planning"],
    "group_space": ["Team workshop", "Group project meeting", "Module tutorial",
                    "Hackathon preparation"],
}

# Term 1 shape: quiet start, reading-week dip, deadline pressure at the end.
WEEK_WEIGHT = {1: 0.55, 2: 0.75, 3: 0.9, 4: 1.0, 5: 1.0, 6: 0.45, 7: 1.0, 8: 1.3, 9: 1.55, 10: 1.7}
DAY_WEIGHT = {0: 1.0, 1: 1.45, 2: 1.5, 3: 1.35, 4: 0.75, 5: 0.25, 6: 0.1}  # Mon..Sun
HOUR_WEIGHT = {8: 0.3, 9: 0.8, 10: 1.1, 11: 1.6, 12: 1.7, 13: 1.6, 14: 1.5, 15: 1.2,
               16: 1.0, 17: 0.7, 18: 0.45, 19: 0.3}
CLOSING = time(21, 0)
ATTEMPTS = 1500  # many attempts saturate the popular rooms at peak times


def sql_str(value):
    return "NULL" if value is None else "'" + str(value).replace("'", "''") + "'"


def weighted(choices):
    items, weights = zip(*choices.items()) if isinstance(choices, dict) else zip(*choices)
    return RNG.choices(items, weights=weights, k=1)[0]


def build_users():
    users = []  # (university_id, full_name, email, role, department_id, course_id, active)
    for uid, name, role, dept in STAFF:
        email = name.lower().replace("dr ", "").replace(" ", ".") + "@uni.example.ac.uk"
        users.append((uid, name, email, role, dept, None, True))
    n = 0
    for course_id, (_code, _name, dept, _w) in enumerate(COURSES, start=1):
        for _ in range(6):
            first, last = FIRST[n], LAST[(n * 7) % len(LAST)]
            uid = f"u{2600001 + n}"
            email = f"{first}.{last}.{n + 1}@student.example.ac.uk".lower()
            users.append((uid, f"{first} {last}", email, "student", dept, course_id, True))
            n += 1
    # one withdrawn student: account deactivated but booking history kept
    u = list(users[-1])
    u[6] = False
    users[-1] = tuple(u)
    return users


def build_bookings(users, term_start, now):
    student_ids = [i for i, u in enumerate(users, start=1) if u[3] == "student"]
    withdrawn_id = len(users)
    course_weight = {c: w for c, (_, _, _, w) in enumerate(COURSES, start=1)}
    user_weights = {uid: course_weight[users[uid - 1][5]] for uid in student_ids}
    tutor_id = 4

    occupied = {r: [] for r in range(1, len(RESOURCES) + 1)}  # non-cancelled (start, end)
    bookings = []

    def free(rid, start, end):
        return all(not (s < end and start < e) for s, e in occupied[rid])

    def attempt(week, day, hour, minute, rid=None):
        start = datetime.combine(term_start + timedelta(weeks=week - 1, days=day), time(hour, minute))

        if rid is None:
            res_weights = {}
            for r_id, r in enumerate(RESOURCES, start=1):
                weight = r[6]
                if r_id == 6 and week >= 8:   # GPU lab demand spikes near deadlines
                    weight *= 2.0
                if r_id == 14 and week <= 2:  # retired room was used before week 3
                    weight = 2.0
                if weight > 0:
                    res_weights[r_id] = weight
            rid = weighted(res_weights)
        name, rtype, _dept, _loc, cap, _active, _w, (lo, hi) = RESOURCES[rid - 1]

        if rtype == "support_session":
            hours = RNG.choice([0.5, 1.0])
        else:
            hours = RNG.randint(int(lo), int(hi))
        end = start + timedelta(hours=hours)
        if end.time() > CLOSING or end.date() != start.date():
            return

        # who books
        if rtype == "group_space" and RNG.random() < 0.25:
            user = tutor_id
        else:
            user = weighted(user_weights)
        if user == withdrawn_id and week > 4:
            return  # withdrew after week 4

        # status depends on whether the booking is in the past
        roll = RNG.random()
        if end <= now:
            status = "cancelled" if roll < 0.13 else "no_show" if roll < 0.20 else "completed"
        else:
            status = "cancelled" if roll < 0.10 else "pending" if roll < 0.20 else "confirmed"
        if rid == 14 and status in ("pending", "confirmed"):
            return

        if status != "cancelled":
            if not free(rid, start, end):
                return  # slot taken: this is the unmet demand that makes a room "overbooked"
            occupied[rid].append((start, end))

        if rtype in ("support_session", "equipment") and cap == 1:
            attendees = 1
        elif rtype == "computer_lab":
            attendees = RNG.randint(1, 12)
        else:
            attendees = RNG.randint(max(1, cap // 3), cap)

        reason = None if RNG.random() < 0.1 else RNG.choice(REASONS[rtype])
        created = start - timedelta(days=RNG.randint(0, 10), hours=RNG.randint(1, 12))
        created = min(created, now - timedelta(hours=1))
        updated = created
        if status == "cancelled":
            updated = min(start, created + timedelta(days=RNG.randint(0, 3), hours=RNG.randint(1, 6)))
        elif status in ("completed", "no_show"):
            updated = end + timedelta(minutes=30)

        bookings.append((user, rid, status, start, end, reason, attendees, created, updated))


    for _ in range(ATTEMPTS):
        attempt(weighted(WEEK_WEIGHT), weighted(DAY_WEIGHT), weighted(HOUR_WEIGHT),
                RNG.choice([0, 0, 0, 30]))

    # Pressure period: in weeks 8-10 students try to book the two main study
    # rooms at almost every peak hour (Tue-Thu, 10:00-15:00). Requests for
    # slots that are already taken are dropped, which is the unmet demand
    # that makes these rooms "overbooked".
    for week in (8, 9, 10):
        for day in (1, 2, 3):
            for hour in range(10, 16):
                for rid in (1, 2):
                    for _ in range(2):
                        attempt(week, day, hour, 0, rid)

    # A deliberate demo case: a cancelled booking overlapping a live one
    # (cancelled bookings never block a slot).
    live = next(b for b in bookings if b[1] == 1 and b[2] in ("confirmed", "completed"))
    bookings.append((student_ids[0], 1, "cancelled", live[3], live[4], "Exam revision", 2,
                     live[7] - timedelta(days=1), live[7] - timedelta(hours=2)))

    bookings = apply_approval_rule(bookings, users)
    bookings.sort(key=lambda b: (b[3], b[1]))
    # Appended after sorting so they get the last ids and every other id stays the same
    bookings += build_waitlist(bookings, student_ids, withdrawn_id, now)
    return bookings


def apply_approval_rule(bookings, users):
    """Give upcoming bookings the status the app would: 'pending' if the booking
    needs admin approval (a student booking equipment), otherwise 'confirmed'.
    No admin has approved anything yet in the demo, so none of those are
    confirmed. Only the status changes (no RNG here), so every other value,
    and every booking id, stays the same."""
    fixed = []
    for b in bookings:
        user, rid, status = b[0], b[1], b[2]
        if status in ("pending", "confirmed"):
            role, rtype = users[user - 1][3], RESOURCES[rid - 1][1]
            status = "pending" if needs_approval(rtype, role) else "confirmed"
            b = (user, rid, status) + b[3:]
        fixed.append(b)
    return fixed


def build_waitlist(bookings, student_ids, withdrawn_id, now):
    """Demo waiting lists: students queueing for upcoming peak slots in the two
    main study rooms. Added after all random choices (no RNG here), so every
    other booking stays exactly the same. Waiting entries don't hold a slot."""
    queue_size = (2, 1, 3, 1, 2, 1)  # people waiting for each of the first six slots
    upcoming = [b for b in bookings
                if b[1] in (1, 2) and b[2] in ("confirmed", "pending") and b[3] >= now]
    upcoming.sort(key=lambda b: (b[3], b[1]))
    eligible = [s for s in student_ids if s != withdrawn_id]
    entries, next_student = [], 0
    for live, size in zip(upcoming, queue_size):
        user, rid, _status, start, end, _reason, attendees, created, _updated = live
        for place in range(size):
            waiter = eligible[next_student % len(eligible)]
            next_student += 1
            if waiter == user:
                waiter = eligible[next_student % len(eligible)]
                next_student += 1
            joined = min(created + timedelta(hours=2 * (place + 1)), now - timedelta(hours=1))
            entries.append((waiter, rid, "waitlisted", start, end, "Waiting for a free slot",
                            attendees, joined, joined))
    return entries


def fmt(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def parse_args():
    parser = argparse.ArgumentParser(description="Generate src/seed.sql sample data.")
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        default=date.today(),
        help="Day the data is generated for, YYYY-MM-DD (default: today).",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    term_start, now = term_dates(args.today)
    term_end = term_start + timedelta(weeks=WEEKS, days=-1)  # Sunday of the last week

    users = build_users()
    bookings = build_bookings(users, term_start, now)

    out = []
    w = out.append
    w("-- =====================================================================")
    w("-- CLR booking system - SAMPLE DATA (synthetic, all people fictional)")
    w("-- Generated by scripts/generate_seed.py - edit that script, not this file.")
    w("-- Load with:  python -m src.cli seed-db --yes   (or: python -m src.cli init-db --seed --yes)")
    w("-- WARNING: deletes ALL existing rows first.")
    w("--")
    w("-- Demo logins (password for every account: Demo@2026)")
    w("--   admin  : alex.morgan@uni.example.ac.uk")
    w("--   staff  : jordan.ellis@uni.example.ac.uk   (Learning Resources Manager)")
    w("--   staff  : sam.okoro@uni.example.ac.uk      (Student Services)")
    w(f"--   student: {users[4][2]}")
    w("--")
    w(f"-- Generated for {args.today}: term runs {term_start} to {term_end} (that day is in week {CURRENT_WEEK}).")
    w(f"-- Bookings ending before {fmt(now)} are past (completed / cancelled / no_show);")
    w("-- later ones are upcoming (confirmed / pending / cancelled / waitlisted).")
    w("-- Re-run scripts/generate_seed.py before a demo to move the dates forward.")
    w(f"-- {len(DEPARTMENTS)} departments, {len(COURSES)} courses, {len(users)} users, "
      f"{len(RESOURCES)} resources, {len(bookings)} bookings")
    w("-- =====================================================================")
    w("")
    w("TRUNCATE bookings, resources, users, courses, departments RESTART IDENTITY CASCADE;")
    w("")

    w("-- Departments (ids 1-5)")
    w("INSERT INTO departments (code, name) VALUES")
    w(",\n".join(f"    ({sql_str(c)}, {sql_str(n)})" for c, n in DEPARTMENTS) + ";")
    w("")

    w("-- Courses (ids 1-6)")
    w("INSERT INTO courses (code, name, department_id) VALUES")
    w(",\n".join(f"    ({sql_str(c)}, {sql_str(n)}, {d})" for c, n, d, _ in COURSES) + ";")
    w("")

    w("-- Users: ids 1-4 staff/admin, ids 5-40 students (6 per course).")
    w(f"-- User {len(users)} is a withdrawn student (enrolled = FALSE).")
    w("INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id, enrolled) VALUES")
    w(",\n".join(
        f"    ({sql_str(u[0])}, {sql_str(u[1])}, {sql_str(u[2])}, {sql_str(PASSWORD_HASH)}, "
        f"{sql_str(u[3])}, {u[4]}, {'NULL' if u[5] is None else u[5]}, {'TRUE' if u[6] else 'FALSE'})"
        for u in users) + ";")
    w("")

    w("-- Resources (ids 1-14). Seminar Pod B has no bookings (underused);")
    w("-- Old Media Room is retired (is_active = FALSE) but keeps its history.")
    w("INSERT INTO resources (name, resource_type, department_id, location, capacity, is_active) VALUES")
    w(",\n".join(
        f"    ({sql_str(r[0])}, {sql_str(r[1])}, {r[2]}, {sql_str(r[3])}, {r[4]}, {'TRUE' if r[5] else 'FALSE'})"
        for r in RESOURCES) + ";")
    w("")

    w("-- Bookings in date order, then the waiting-list entries")
    w("INSERT INTO bookings (user_id, resource_id, status, start_at, end_at, reason, attendees, created_at, updated_at) VALUES")
    w(",\n".join(
        f"    ({b[0]}, {b[1]}, {sql_str(b[2])}, '{fmt(b[3])}', '{fmt(b[4])}', {sql_str(b[5])}, "
        f"{b[6]}, '{fmt(b[7])}', '{fmt(b[8])}')"
        for b in bookings) + ";")
    w("")

    OUTPUT.write_text("\n".join(out), encoding="utf-8")
    print(f"Wrote {OUTPUT}: {len(users)} users, {len(bookings)} bookings, term {term_start} to {term_end}")


if __name__ == "__main__":
    main()
