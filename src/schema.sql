-- =====================================================================
-- Campus Learning Resources (CLR) booking system - database schema
-- PostgreSQL 13+. Run with:  python -m src.cli init-db --yes  (add --seed for the demo data)
--
-- Design notes
--   * Roles, resource types and booking statuses are PostgreSQL ENUM
--     types (merged into users / resources / bookings instead of separate
--     lookup tables). The same values are listed in src/constants.py.
--   * start_at / end_at are real TIMESTAMP columns, so day-of-week and
--     hour-of-day analytics come straight from EXTRACT().
--   * Booking clashes are prevented by an EXCLUDE constraint, so the
--     database itself refuses a double booking even if the Python code
--     has a bug. Capacity is checked by a trigger.
--   * Running this file drops and recreates everything (fresh start).
-- =====================================================================

-- btree_gist lets one GiST index combine "=" on resource_id with
-- "overlaps" on a time range (needed for the EXCLUDE constraint).
-- It is a trusted extension, so the database owner can create it.
CREATE EXTENSION IF NOT EXISTS btree_gist;

DROP TABLE IF EXISTS bookings    CASCADE;
DROP TABLE IF EXISTS resources   CASCADE;
DROP TABLE IF EXISTS users       CASCADE;
DROP TABLE IF EXISTS courses     CASCADE;
DROP TABLE IF EXISTS departments CASCADE;
DROP FUNCTION IF EXISTS check_booking_capacity() CASCADE;
DROP FUNCTION IF EXISTS touch_updated_at()       CASCADE;
DROP TYPE IF EXISTS user_role;
DROP TYPE IF EXISTS resource_type;
DROP TYPE IF EXISTS booking_status;

-- ---------------------------------------------------------------------
-- Enum types (replace the roles, resource_types and booking_statuses
-- lookup tables)
-- ---------------------------------------------------------------------
CREATE TYPE user_role AS ENUM ('student', 'staff', 'admin');

CREATE TYPE resource_type AS ENUM (
    'study_room', 'computer_lab', 'equipment', 'support_session', 'group_space'
);

-- 'pending'    : holds the slot, waiting for staff/admin approval
--                (student equipment bookings start here)
-- 'waitlisted' : a place in the queue for a slot that is already taken;
--                it does NOT hold the slot. Queue order is created_at.
CREATE TYPE booking_status AS ENUM (
    'pending', 'confirmed', 'cancelled', 'completed', 'no_show', 'waitlisted'
);

-- ---------------------------------------------------------------------
-- departments
-- ---------------------------------------------------------------------
CREATE TABLE departments (
    id    INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code  VARCHAR(20)  NOT NULL UNIQUE,
    name  VARCHAR(120) NOT NULL
);

-- ---------------------------------------------------------------------
-- courses (each belongs to one department)
-- ---------------------------------------------------------------------
CREATE TABLE courses (
    id             INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code           VARCHAR(20)  NOT NULL UNIQUE,
    name           VARCHAR(120) NOT NULL,
    department_id  INTEGER      NOT NULL
        REFERENCES departments (id) ON DELETE RESTRICT
);

-- ---------------------------------------------------------------------
-- users (students, staff and admins)
-- ---------------------------------------------------------------------
CREATE TABLE users (
    id             INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id  VARCHAR(20)  NOT NULL UNIQUE,
    full_name      VARCHAR(120) NOT NULL,
    email          VARCHAR(254) NOT NULL,
    password_hash  VARCHAR(255) NOT NULL,
    role           user_role    NOT NULL DEFAULT 'student',
    department_id  INTEGER      NOT NULL
        REFERENCES departments (id) ON DELETE RESTRICT,
    course_id      INTEGER
        REFERENCES courses (id) ON DELETE RESTRICT,
    enrolled       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMP(0) NOT NULL DEFAULT LOCALTIMESTAMP(0),
    -- students must be enrolled on a course; staff and admins need not be
    CONSTRAINT users_student_needs_course
        CHECK (role <> 'student' OR course_id IS NOT NULL)
);

-- emails are unique regardless of upper/lower case
CREATE UNIQUE INDEX users_email_unique ON users (LOWER(email));

-- ---------------------------------------------------------------------
-- resources
-- ---------------------------------------------------------------------
CREATE TABLE resources (
    id             INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name           VARCHAR(120)  NOT NULL UNIQUE,
    resource_type  resource_type NOT NULL,
    department_id  INTEGER       NOT NULL
        REFERENCES departments (id) ON DELETE RESTRICT,
    location       VARCHAR(120),
    capacity       INTEGER       NOT NULL DEFAULT 1
        CONSTRAINT resources_capacity_positive CHECK (capacity > 0),
    is_active      BOOLEAN       NOT NULL DEFAULT TRUE
);

-- ---------------------------------------------------------------------
-- bookings
-- ---------------------------------------------------------------------
CREATE TABLE bookings (
    id           INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id      INTEGER        NOT NULL
        REFERENCES users (id) ON DELETE RESTRICT,
    resource_id  INTEGER        NOT NULL
        REFERENCES resources (id) ON DELETE RESTRICT,
    status       booking_status NOT NULL DEFAULT 'confirmed',
    start_at     TIMESTAMP(0)   NOT NULL,
    end_at       TIMESTAMP(0)   NOT NULL,
    reason       VARCHAR(255),
    attendees    INTEGER        NOT NULL DEFAULT 1
        CONSTRAINT bookings_attendees_positive CHECK (attendees >= 1),
    created_at   TIMESTAMP(0)   NOT NULL DEFAULT LOCALTIMESTAMP(0),
    updated_at   TIMESTAMP(0)   NOT NULL DEFAULT LOCALTIMESTAMP(0),

    CONSTRAINT bookings_end_after_start CHECK (end_at > start_at),

    -- Clash rule: no two bookings that hold a slot (anything except
    -- cancelled and waitlisted) for the same resource may overlap in time.
    -- '[)' means start included, end excluded, so back-to-back bookings
    -- (10:00-11:00 then 11:00-12:00) are allowed.
    CONSTRAINT bookings_no_clash EXCLUDE USING gist (
        resource_id WITH =,
        tsrange(start_at, end_at, '[)') WITH &&
    ) WHERE (status NOT IN ('cancelled', 'waitlisted')),

    -- A user can only be in the queue once for overlapping times on a resource.
    CONSTRAINT bookings_one_waitlist_place EXCLUDE USING gist (
        user_id WITH =,
        resource_id WITH =,
        tsrange(start_at, end_at, '[)') WITH &&
    ) WHERE (status = 'waitlisted')
);

-- Indexes for common lookups and the analytics queries
CREATE INDEX bookings_user_idx           ON bookings (user_id);
CREATE INDEX bookings_status_idx         ON bookings (status);
CREATE INDEX bookings_resource_start_idx ON bookings (resource_id, start_at);
CREATE INDEX users_course_idx            ON users (course_id);
-- The waiting list for a resource, oldest first
CREATE INDEX bookings_waitlist_idx       ON bookings (resource_id, created_at, id)
    WHERE status = 'waitlisted';

-- ---------------------------------------------------------------------
-- Trigger: attendees must fit the resource's capacity
-- ---------------------------------------------------------------------
CREATE FUNCTION check_booking_capacity() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    max_capacity INTEGER;
BEGIN
    SELECT capacity INTO max_capacity FROM resources WHERE id = NEW.resource_id;
    IF NEW.attendees > max_capacity THEN
        RAISE EXCEPTION 'Attendees (%) exceed resource capacity (%)',
                        NEW.attendees, max_capacity
              USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER bookings_capacity_check
BEFORE INSERT OR UPDATE OF attendees, resource_id ON bookings
FOR EACH ROW EXECUTE FUNCTION check_booking_capacity();

-- ---------------------------------------------------------------------
-- Trigger: keep updated_at current on every change
-- ---------------------------------------------------------------------
CREATE FUNCTION touch_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := LOCALTIMESTAMP(0);
    RETURN NEW;
END;
$$;

CREATE TRIGGER bookings_touch_updated_at
BEFORE UPDATE ON bookings
FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
