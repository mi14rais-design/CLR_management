"""Shared pytest fixtures.

Tests run against the real `clr` database (DATABASE_URL), but every test runs
inside a transaction that is ROLLED BACK at the end. Nothing a test inserts,
updates or deletes is ever saved, so your data is left exactly as it was.

Rules for test code: never call conn.commit().

Before the first run, create the tables:  flask --app src init-db --seed
"""
import os

import psycopg
import pytest
from dotenv import load_dotenv
from psycopg.rows import dict_row

from src import DEFAULT_DATABASE_URL
from src.db import SEED_FILE, run_sql_file

load_dotenv()  # read DATABASE_URL from .env if present
DATABASE_URL = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


@pytest.fixture(scope="session")
def database_ready():
    """Skip the database tests with a clear message if PostgreSQL isn't set up."""
    try:
        check = psycopg.connect(DATABASE_URL, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"Cannot connect to PostgreSQL ({exc}). Check DATABASE_URL in .env.")
    with check:
        has_tables = check.execute("SELECT to_regclass('public.bookings') IS NOT NULL").fetchone()[0]
    if not has_tables:
        pytest.skip("Tables not found. Run: flask --app src init-db --seed")


@pytest.fixture
def conn(database_ready):
    """A connection whose work is always rolled back after the test."""
    connection = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


@pytest.fixture
def ids(conn):
    """Insert test-only reference rows and return their ids.

    Names start with 'TEST' so they can never collide with the seed data.
    """

    def one(sql, params=()):
        return conn.execute(sql + " RETURNING id", params).fetchone()["id"]

    dept = one("INSERT INTO departments (code, name) VALUES ('TEST', 'Test Department')")
    course = one(
        "INSERT INTO courses (code, name, department_id) VALUES ('TEST-C', 'Test Course', %s)",
        (dept,),
    )
    student = one(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id, course_id) "
        "VALUES ('TEST-U1', 'Test Student', 'test.student@test.invalid', 'hash', 'student', %s, %s)",
        (dept, course),
    )
    staff = one(
        "INSERT INTO users (university_id, full_name, email, password_hash, role, department_id) "
        "VALUES ('TEST-S1', 'Test Staff', 'test.staff@test.invalid', 'hash', 'staff', %s)",
        (dept,),
    )
    room = one(
        "INSERT INTO resources (name, resource_type, department_id, location, capacity) "
        "VALUES ('TEST Study Room', 'study_room', %s, 'Test Building', 6)",
        (dept,),
    )
    lab = one(
        "INSERT INTO resources (name, resource_type, department_id, location, capacity) "
        "VALUES ('TEST Lab', 'computer_lab', %s, 'Test Building', 30)",
        (dept,),
    )
    return {"dept": dept, "course": course, "student": student, "staff": staff, "room": room, "lab": lab}


@pytest.fixture
def add_booking(conn, ids):
    """Returns a helper that inserts a booking (for the test student by default) and gives its id."""

    def _add(start_at, end_at, status="confirmed", resource=None, user=None, attendees=1):
        return conn.execute(
            "INSERT INTO bookings (user_id, resource_id, status, start_at, end_at, reason, attendees) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                user or ids["student"],
                resource or ids["room"],
                status,
                start_at,
                end_at,
                "Group project",
                attendees,
            ),
        ).fetchone()["id"]

    return _add


@pytest.fixture
def seeded(conn):
    """The connection with seed.sql freshly loaded (rolled back afterwards)."""
    run_sql_file(conn, SEED_FILE)
    return conn
