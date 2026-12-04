"""Command-line interface for the CLR booking system.

Talks to PostgreSQL directly through the service functions in src/services.
Run from the project folder:

    python -m src.cli init-db --seed --yes  (first time only: build the tables, load demo data)
    python -m src.cli login u2600001        (asks for the password)
    python -m src.cli whoami
    python -m src.cli resources
    python -m src.cli book --resource 4 --start "2026-12-02 10:00" --end "2026-12-02 11:00"
    python -m src.cli book --resource 4 --start "2026-12-02 10:00" --end "2026-12-02 11:00" --waitlist
    python -m src.cli waitlist
    python -m src.cli logout

Every command except login, logout, init-db and seed-db needs a login session. What each role may do is
defined in src/services/auth_service.py. Read commands never change data;
book, update, cancel, approve, reject, status and delete commit their change.
"""
import argparse
import getpass
import hashlib
import hmac
import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from src import config
from src import db as setup_db
from src.constants import BOOKING_STATUSES, RESOURCE_TYPES, ROLES, WAITLISTED
from src.errors import AuthenticationError, BookingClashError, ServiceError
from src.services import auth_service as auth
from src.services import booking_service as bookings
from src.services import resource_service as resources

SESSION_FILE = Path(os.getcwd()) / "instance" / "cli_session.json"  # instance/ is gitignored
SESSION_HOURS = 8


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def connect():
    return psycopg.connect(config.database_url(), row_factory=dict_row)


# ---------------------------------------------------------------------------
# Login session: a small file signed with SECRET_KEY so it can't be edited
# to become another user. It lasts SESSION_HOURS, or until `logout`.
# ---------------------------------------------------------------------------
def _sign(payload):
    key = os.environ.get("SECRET_KEY", "dev").encode()
    return hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()


def save_session(user_id):
    expires = (datetime.now() + timedelta(hours=SESSION_HOURS)).isoformat(timespec="seconds")
    payload = f"{user_id}|{expires}"
    SESSION_FILE.parent.mkdir(exist_ok=True)
    SESSION_FILE.write_text(json.dumps({"user_id": user_id, "expires": expires, "sig": _sign(payload)}))
    return expires


def clear_session():
    SESSION_FILE.unlink(missing_ok=True)


def session_user_id():
    """The logged-in user's id, or raise AuthenticationError."""
    try:
        data = json.loads(SESSION_FILE.read_text())
        payload = f"{data['user_id']}|{data['expires']}"
        valid = hmac.compare_digest(data["sig"], _sign(payload))
        expires = datetime.fromisoformat(data["expires"])
    except (OSError, ValueError, KeyError, TypeError):
        raise AuthenticationError("You are not logged in. Run: python -m src.cli login <university ID>")
    if not valid:
        clear_session()
        raise AuthenticationError("Your session is invalid. Please log in again.")
    if expires < datetime.now():
        clear_session()
        raise AuthenticationError("Your session has expired. Please log in again.")
    return data["user_id"]


DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y")
TIME_FORMATS = ("%H:%M", "%H:%M:%S", "%H.%M", "%H%M")


def parse_date(text):
    """Accepts 2026-12-02, 02/12/2026, 02-12-2026 or 02.12.2026 (day first)."""
    text = text.strip()
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(text, f).date()
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"'{text}' is not a date like 2026-12-02 or 02/12/2026")


def parse_datetime(text):
    """A date (any parse_date format) plus a time, separated by a space or 'T'."""
    parts = text.strip().replace("T", " ").split()
    if len(parts) == 2:
        try:
            day = parse_date(parts[0])
        except argparse.ArgumentTypeError:
            day = None
        if day is not None:
            for f in TIME_FORMATS:
                try:
                    return datetime.combine(day, datetime.strptime(parts[1], f).time())
                except ValueError:
                    pass
    raise argparse.ArgumentTypeError(
        f"'{text}' is not a date and time like \"2026-12-02 10:00\" or \"02/12/2026 10:00\""
    )


class DateTimeAction(argparse.Action):
    """Lets the date and time be given quoted ("2026-12-02 10:00") or unquoted (2026-12-02 10:00)."""

    def __call__(self, parser, namespace, values, option_string=None):
        try:
            setattr(namespace, self.dest, parse_datetime(" ".join(values)))
        except argparse.ArgumentTypeError as exc:
            parser.error(f"argument {option_string}: {exc}")


def fmt(value):
    if value is None:
        return "-"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    return str(value)


def print_table(rows, columns):
    """columns: list of (key, header)."""
    if not rows:
        print("(none)")
        return
    cells = [[fmt(r[k]) for k, _ in columns] for r in rows]
    widths = [max(len(h), *(len(c[i]) for c in cells)) for i, (_, h) in enumerate(columns)]
    print("  ".join(h.ljust(w) for (_, h), w in zip(columns, widths)))
    print("  ".join("-" * w for w in widths))
    for c in cells:
        print("  ".join(v.ljust(w) for v, w in zip(c, widths)))
    print(f"\n{len(rows)} row(s)")


HIDDEN_FIELDS = {"password_hash", "user_role", "promoted"}


def print_record(row):
    shown = {k: v for k, v in row.items()
             if k not in HIDDEN_FIELDS and not (k == "waitlist_position" and v is None)}
    width = max(len(k) for k in shown)
    for k, v in shown.items():
        print(f"{k.ljust(width)}  {fmt(v)}")


def status_label(row):
    """'waitlisted #2' for a waiting-list entry (its place in the queue), else the status."""
    if row["status"] == WAITLISTED and row.get("waitlist_position"):
        return f"waitlisted #{row['waitlist_position']}"
    return row["status"]


def with_status_labels(rows):
    for r in rows:
        r["status_label"] = status_label(r)
    return rows


def report_promoted(promoted):
    """Tell the user which waiting-list entries got the freed slot."""
    for b in promoted:
        what = "confirmed" if b["status"] == "confirmed" else "pending (needs admin approval)"
        print(f"Waiting list: booking #{b['id']} for {b['user_name']} "
              f"({fmt(b['start_at'])} - {b['end_at']:%H:%M}) is now {what}.")


BOOKING_COLUMNS = [
    ("id", "ID"), ("start_at", "Start"), ("end_at", "End"), ("status_label", "Status"),
    ("resource_name", "Resource"), ("user_name", "Booked by"), ("attendees", "People"),
]


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def cmd_login(conn, args, user):
    password = args.password if args.password is not None else getpass.getpass("Password: ")
    found = auth.authenticate(conn, args.login, password)
    expires = save_session(found["id"])
    print(f"Logged in as {found['full_name']} ({found['role']}) until {expires.replace('T', ' ')}.")


def cmd_init_db(conn, args, user):
    if not args.yes:
        print("This deletes every table and ALL data, then rebuilds the empty tables"
              + (" and loads the demo data." if args.seed else "."))
        print("Run again with --yes to confirm.")
        return
    setup_db.init_db(conn)
    conn.commit()
    print("Built the tables.")
    if args.seed:
        setup_db.seed_db(conn)
        conn.commit()
        print("Loaded the demo data.")


def cmd_seed_db(conn, args, user):
    if not args.yes:
        print("This deletes ALL users, resources and bookings and loads the demo data in their place.")
        print("Run again with --yes to confirm.")
        return
    setup_db.seed_db(conn)
    conn.commit()
    print("Loaded the demo data.")


def cmd_logout(conn, args, user):
    clear_session()
    print("Logged out.")


def cmd_whoami(conn, args, user):
    print(f"{user['full_name']} ({user['university_id']}), role: {user['role']}, user id: {user['id']}")


def cmd_resources(conn, args, user):
    rows = resources.list_resources(conn, resource_type=args.type, active_only=not args.all)
    print_table(rows, [
        ("id", "ID"), ("name", "Name"), ("resource_type", "Type"), ("location", "Location"),
        ("capacity", "Capacity"), ("department_code", "Dept"), ("is_active", "Active"),
    ])


def cmd_resource(conn, args, user):
    print_record(resources.get_resource(conn, args.id))


def cmd_users(conn, args, user):
    auth.require_can_view_users(user)
    rows = conn.execute(
        """
        SELECT u.id, u.university_id, u.full_name, u.role, d.code AS dept, c.code AS course
        FROM users u
        JOIN departments d ON d.id = u.department_id
        LEFT JOIN courses c ON c.id = u.course_id
        WHERE (%s::user_role IS NULL OR u.role = %s::user_role)
        ORDER BY u.id
        """,
        (args.role, args.role),
    ).fetchall()
    print_table(rows, [
        ("id", "ID"), ("university_id", "Univ ID"), ("full_name", "Name"),
        ("role", "Role"), ("dept", "Dept"), ("course", "Course"),
    ])


def cmd_bookings(conn, args, user):
    rows = bookings.list_bookings(
        conn, user_id=auth.bookings_filter_user(user, args.user),
        resource_id=args.resource, status=args.status,
        date_from=args.date_from, date_to=args.date_to, limit=args.limit,
    )
    print_table(with_status_labels(rows), BOOKING_COLUMNS)


def cmd_booking(conn, args, user):
    booking = bookings.get_booking(conn, args.id)
    auth.check_view_booking(user, booking)
    print_record(booking)


def cmd_slots(conn, args, user):
    resource = resources.get_resource(conn, args.resource_id)
    day = args.date or date.today()
    print(f"Free slots for {resource['name']} on {day:%a %d %b %Y}:")
    slots = bookings.free_slots(conn, args.resource_id, day)
    if not slots:
        print("  (fully booked)")
    for start, end in slots:
        print(f"  {start:%H:%M} - {end:%H:%M}")


def cmd_available(conn, args, user):
    rows = bookings.find_available_resources(
        conn, args.start, args.end, resource_type=args.type, min_capacity=args.min_capacity,
    )
    print(f"Free from {fmt(args.start)} to {fmt(args.end)}:")
    print_table(rows, [
        ("id", "ID"), ("name", "Name"), ("resource_type", "Type"),
        ("location", "Location"), ("capacity", "Capacity"),
    ])


def cmd_book(conn, args, user):
    row = bookings.create_booking(
        conn, user_id=auth.booking_owner(user, args.user), resource_id=args.resource,
        start_at=args.start, end_at=args.end, reason=args.reason, attendees=args.attendees,
        waitlist=args.waitlist, approved=auth.can_approve_bookings(user),
    )
    conn.commit()
    if row["status"] == WAITLISTED:
        print(f"{row['resource_name']} is already booked at that time, so you have joined the waiting list.")
        print(f"Booking #{row['id']} is number {row['waitlist_position']} in the queue. It becomes a "
              f"booking automatically if the slot frees up.\n")
    elif row["status"] == "pending":
        print(f"Booking #{row['id']} created. It needs approval from an admin "
              f"before it is confirmed.\n")
    else:
        print(f"Booking #{row['id']} created.\n")
    print_record(row)


def cmd_update(conn, args, user):
    """Start, end and attendees only; the service enforces that and the capacity limit."""
    before = bookings.get_booking(conn, args.id)
    auth.check_change_booking(user, before)
    result = bookings.update_booking(
        conn, args.id, start_at=args.start, end_at=args.end, attendees=args.attendees,
        approved=auth.can_approve_bookings(user),
    )
    conn.commit()
    after = bookings.get_booking(conn, args.id)

    print(f"Booking #{args.id} updated.\n")
    for key in ("start_at", "end_at", "attendees", "status"):
        if before[key] != after[key]:
            print(f"  {key}: {fmt(before[key])} -> {fmt(after[key])}")
    if before["status"] != after["status"] == "pending":
        print("  (changed equipment bookings need admin approval again)")
    print()
    print_record(after)
    report_promoted(result["promoted"])


def cmd_cancel(conn, args, user):
    booking = bookings.get_booking(conn, args.id)
    auth.check_change_booking(user, booking)
    result = bookings.cancel_booking(conn, args.id)
    conn.commit()
    if booking["status"] == WAITLISTED:
        print(f"Booking #{args.id} cancelled: left the waiting list.")
    else:
        print(f"Booking #{args.id} cancelled.")
    report_promoted(result["promoted"])


def cmd_waitlist(conn, args, user):
    rows = bookings.list_waitlist(
        conn, resource_id=args.resource, user_id=auth.bookings_filter_user(user, args.user), day=args.date,
    )
    print_table(rows, [
        ("resource_name", "Resource"), ("start_at", "Start"), ("end_at", "End"),
        ("waitlist_position", "Queue #"), ("id", "Booking ID"), ("user_name", "Waiting"),
        ("created_at", "Joined"),
    ])


def cmd_approve(conn, args, user):
    auth.check_approve_booking(user)
    row = bookings.approve_booking(conn, args.id)
    conn.commit()
    print(f"Booking #{args.id} approved: {row['resource_name']}, {fmt(row['start_at'])} - "
          f"{row['end_at']:%H:%M} for {row['user_name']} is confirmed.")


def cmd_reject(conn, args, user):
    auth.check_approve_booking(user)
    result = bookings.reject_booking(conn, args.id)
    conn.commit()
    print(f"Booking #{args.id} rejected (cancelled).")
    report_promoted(result["promoted"])


def cmd_status(conn, args, user):
    auth.require_admin(user, "set a booking's status")
    result = bookings.set_status(conn, args.id, args.status)
    conn.commit()
    print(f"Booking #{args.id} is now {args.status}.")
    report_promoted(result["promoted"])


def cmd_delete(conn, args, user):
    auth.check_delete_booking(user)
    booking = bookings.get_booking(conn, args.id)
    if not args.yes:
        print(f"This permanently deletes booking #{args.id} ({booking['resource_name']}, "
              f"{fmt(booking['start_at'])}, {booking['user_name']}). It cannot be undone.")
        print("Run again with --yes to confirm, or use `cancel` to keep the history.")
        return
    promoted = bookings.delete_booking(conn, args.id)
    conn.commit()
    print(f"Booking #{args.id} permanently deleted.")
    report_promoted(promoted)


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------
def build_parser():
    p = argparse.ArgumentParser(prog="python -m src.cli", description="CLR booking system")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    s = sub.add_parser("init-db", help="setup: delete everything and rebuild the tables")
    s.add_argument("--seed", action="store_true", help="also load the demo data")
    s.add_argument("--yes", action="store_true", help="confirm (all data is deleted)")
    s.set_defaults(func=cmd_init_db, needs_login=False)

    s = sub.add_parser("seed-db", help="setup: replace all data with the demo data")
    s.add_argument("--yes", action="store_true", help="confirm (all data is replaced)")
    s.set_defaults(func=cmd_seed_db, needs_login=False)

    s = sub.add_parser("login", help="log in with your university ID or email")
    s.add_argument("login", metavar="ID_OR_EMAIL")
    s.add_argument("--password", help="for scripts only; leave out to be asked (input hidden)")
    s.set_defaults(func=cmd_login, needs_login=False)

    s = sub.add_parser("logout", help="end your session")
    s.set_defaults(func=cmd_logout, needs_login=False)

    s = sub.add_parser("whoami", help="show who is logged in")
    s.set_defaults(func=cmd_whoami)

    s = sub.add_parser("resources", help="list resources")
    s.add_argument("--type", choices=RESOURCE_TYPES)
    s.add_argument("--all", action="store_true", help="include retired resources")
    s.set_defaults(func=cmd_resources)

    s = sub.add_parser("resource", help="show one resource")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_resource)

    s = sub.add_parser("users", help="admin: list users")
    s.add_argument("--role", choices=ROLES)
    s.set_defaults(func=cmd_users)

    s = sub.add_parser("bookings", help="list bookings, newest first (students: own only)")
    s.add_argument("--user", type=int, help="staff and admin only")
    s.add_argument("--resource", type=int)
    s.add_argument("--status", choices=BOOKING_STATUSES)
    s.add_argument("--from", dest="date_from", type=parse_date, metavar="YYYY-MM-DD")
    s.add_argument("--to", dest="date_to", type=parse_date, metavar="YYYY-MM-DD")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(func=cmd_bookings)

    s = sub.add_parser("booking", help="show one booking")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_booking)

    s = sub.add_parser("slots", help="free time slots for a resource on a day")
    s.add_argument("resource_id", type=int)
    s.add_argument("--date", type=parse_date, metavar="YYYY-MM-DD", help="default: today")
    s.set_defaults(func=cmd_slots)

    s = sub.add_parser("available", help="resources free for a whole time range")
    s.add_argument("--start", nargs="+", action=DateTimeAction, required=True, metavar=("DATE", "TIME"))
    s.add_argument("--end", nargs="+", action=DateTimeAction, required=True, metavar=("DATE", "TIME"))
    s.add_argument("--type", choices=RESOURCE_TYPES)
    s.add_argument("--min-capacity", type=int, default=1)
    s.set_defaults(func=cmd_available)

    s = sub.add_parser("book", help="create a booking (saves to the database)")
    s.add_argument("--user", type=int, help="admin only: book for another user (default: yourself)")
    s.add_argument("--resource", type=int, required=True)
    s.add_argument("--start", nargs="+", action=DateTimeAction, required=True, metavar=("DATE", "TIME"))
    s.add_argument("--end", nargs="+", action=DateTimeAction, required=True, metavar=("DATE", "TIME"))
    s.add_argument("--reason")
    s.add_argument("--attendees", type=int, default=1)
    s.add_argument("--waitlist", action="store_true",
                   help="if the slot is taken, join its waiting list instead of failing")
    s.set_defaults(func=cmd_book)

    s = sub.add_parser(
        "update", help="change a booking's start, end or attendees (saves to the database)",
        description="Change a pending/confirmed booking's start time, end time or number of "
                    "attendees. Anything you leave out keeps its current value.",
    )
    s.add_argument("id", type=int)
    s.add_argument("--start", nargs="+", action=DateTimeAction, metavar=("DATE", "TIME"))
    s.add_argument("--end", nargs="+", action=DateTimeAction, metavar=("DATE", "TIME"))
    s.add_argument("--attendees", type=int, help="1 up to the resource's capacity")
    s.set_defaults(func=cmd_update)

    s = sub.add_parser("cancel", help="cancel a booking or leave a waiting list (saves to the database)")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_cancel)

    s = sub.add_parser("waitlist", help="waiting-list entries in queue order (students: own only)")
    s.add_argument("--resource", type=int)
    s.add_argument("--user", type=int, help="staff and admin only")
    s.add_argument("--date", type=parse_date, metavar="YYYY-MM-DD")
    s.set_defaults(func=cmd_waitlist)

    s = sub.add_parser("approve", help="admin: confirm a pending booking (saves to the database)")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_approve)

    s = sub.add_parser("reject", help="admin: turn down a pending booking (saves to the database)")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_reject)

    s = sub.add_parser("status", help="admin: set any booking status (saves to the database)")
    s.add_argument("id", type=int)
    s.add_argument("status", choices=[st for st in BOOKING_STATUSES if st != WAITLISTED])
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("delete", help="admin: permanently delete a booking")
    s.add_argument("id", type=int)
    s.add_argument("--yes", action="store_true", help="confirm the permanent delete")
    s.set_defaults(func=cmd_delete)

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    config.load_env()
    try:
        conn = connect()
    except psycopg.OperationalError as exc:
        print(f"Cannot connect to PostgreSQL: {exc}\nCheck DATABASE_URL in .env.", file=sys.stderr)
        return 2
    with conn:
        try:
            user = None
            if getattr(args, "needs_login", True):
                user_id = session_user_id()
                try:
                    user = auth.get_user(conn, user_id)
                except ServiceError:  # the account no longer exists
                    clear_session()
                    raise AuthenticationError("Your account was not found. Please log in again.")
            args.func(conn, args, user)
        except BookingClashError as exc:
            conn.rollback()
            print(f"Error: {exc}", file=sys.stderr)
            for c in exc.conflicts:
                print(f"  clashes with booking #{c['id']}: {fmt(c['start_at'])} - {fmt(c['end_at'])}",
                      file=sys.stderr)
            if args.command == "book":
                print("Add --waitlist to join the waiting list for this time.", file=sys.stderr)
            return 1
        except ServiceError as exc:
            conn.rollback()
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
