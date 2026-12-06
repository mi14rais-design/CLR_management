# BookMySpace: Student & Staff Portal

**BookMySpace** (`student_portal/`) is the Streamlit frontend for students, staff, and admins to sign in and manage Campus Learning Resources (CLR) bookings. It shares the same PostgreSQL database, service layer (`src/services/`), and light visual theme (`.streamlit/config.toml`) as the group's **BookMySpace analytics dashboard** (`src/dashboard/`).

---

## How to run (Windows)

1. **Open PowerShell inside the project folder:**
   ```powershell
   cd C:\Users\satvi\OneDrive\Desktop\Set\CLR_management
   ```

2. **Start the BookMySpace app:**
   ```powershell
   .\.venv\Scripts\python.exe -m streamlit run student_portal/app.py
   ```
   *(Using `.venv\Scripts\python.exe -m streamlit` works even if PowerShell blocks `.ps1` activation or Windows Application Control blocks `.venv\Scripts\streamlit.exe`.)*

3. **Open in your browser:**
   - Visit **http://localhost:8501**

4. **Demo logins (password for every account: `Demo@2026`):**

   | Role | University ID | Email | Name |
   |---|---|---|---|
   | Student | `u2600001` | `aisha.ahmed.1@student.example.ac.uk` | Aisha Ahmed |
   | Staff | `s1000002` | `jordan.ellis@uni.example.ac.uk` | Jordan Ellis |
   | Admin | `s1000001` | `alex.morgan@uni.example.ac.uk` | Alex Morgan |

5. **How to stop the app:**
   - Click inside the PowerShell terminal running Streamlit and press **`Ctrl + C`**.

### Restarting PostgreSQL, venv, or seeding the database (if needed)
- **Check/start PostgreSQL 16 service** (run in an Administrator PowerShell if stopped):
  ```powershell
  Get-Service postgresql-x64-16
  Start-Service postgresql-x64-16
  ```
- **Re-create or activate the virtual environment** (if ever needed):
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  ```
- **Re-seed the database with fresh demo data** (wipes existing rows first):
  ```powershell
  .\.venv\Scripts\python.exe -m src.cli init-db --seed --yes
  ```
- **Run the full test suite:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest
  ```

---

## Pages & Features

- **Login (`student_portal/login.py`):** Sign in with University ID or email and password (`auth_service.authenticate()`), with inline empty-field checks, uniform invalid-credential errors, and clean session logout.
- **Portal Home (`student_portal/views/home.py`):** Role-aware summary showing your role badge, University ID, department, course (for students), account status (`Enrolled` / `Withdrawn` for students; `Active account` / `Inactive account` for staff and admins), and role permissions.
- **My Bookings (`student_portal/views/my_bookings.py`):** View and filter your own bookings (keyword, status, resource type, date range), reschedule/edit time and attendees (`booking_service.update_booking()` with conflict details and explicit notice that resource and reason cannot be changed), and cancel with a 24-hour late-cancellation warning and confirmation step.
- **Analytics dashboard link — Staff & Admin (`student_portal/sidebar.py`):** the sidebar has an **Analytics dashboard** link that opens the BookMySpace analytics dashboard in a new tab. It is a separate app with its own login (same university ID and password), so start it too: `streamlit run src/dashboard/app.py --server.port 8502`. Set `ANALYTICS_URL` in `.env` if it runs elsewhere.
- **Waiting lists:** on **Find availability**, resources already booked at the chosen time get a **Join waiting list** button; joining shows your place in the queue. In **My bookings** a waiting-list entry shows as e.g. **Waitlisted · #2 in queue** and can be left with **Leave waiting list** (it can't be edited). When the slot frees up, the person who has waited longest gets it automatically. Waiting-list entries are not counted in **My activity**.
- **Approvals — Admin Only (`student_portal/views/approvals.py`):** students' equipment bookings show as **Pending** ("Waiting for admin approval") and hold the slot until an admin approves or rejects them here. Rejecting asks for confirmation, cancels the booking and gives the slot to the waiting list. Staff and admin bookings, and bookings an admin makes for a student, are confirmed straight away. Staff cannot approve.
- **Find Availability (`student_portal/views/availability.py`):** Search free resources by date, time window, resource type, and minimum capacity (`booking_service.find_available_resources()`), inspect daily free windows (`booking_service.free_slots()`), and create a booking directly (`booking_service.create_booking()`).
- **My Activity (`student_portal/views/my_activity.py`):** Personal metrics (bookings, hours booked, cancellations including within-24h late cancellations, upcoming/completed/no-show counts) and visual bar charts by resource, status, and week.
- **Students — Admin Only (`student_portal/views/students.py`):** Search student accounts, inspect a student's profile and bookings, and create, reschedule, or cancel bookings on their behalf using `auth_service` and `booking_service`.

---

## Design Decisions (Plain-English Summary for Q&A)

- **Shared visual system & stack:** Built in Streamlit matching `.streamlit/config.toml` (`#ffffff` background, `#f0f2f6` 280px sidebar, `#31333f` text, `#ff4b4b` accent, `#257de0` focus/chart blue, `#f47230` warning/cancellation orange) so it merges cleanly alongside `src/dashboard/` (the **BookMySpace analytics dashboard**).
- **Privacy & session scoping (`student_portal/queries.py`):** All SQL queries are `%s` / `%(name)s` parameterised. Student bookings and student activity queries always filter by `session.current_user()["id"]`, never an ID read from the URL or page input, so students can never inspect other students' records.
- **Non-blocking reads + safe transactions (`student_portal/db.py`, `actions.py`):** Connections open with `autocommit=True` so read queries never leave `idle in transaction` locks on PostgreSQL, while write actions wrap `booking_service` calls inside `with db.transaction(conn):`.
- **Edit-booking scope:** The backend `booking_service.update_booking()` only permits updating `start_at`, `end_at`, and `attendees` (not `resource_id` or `reason`), so the UI exposes only those fields and explains the rule clearly on screen.
- **24-hour cancellation warning:** The backend (`booking_service.cancel_booking()`) allows cancelling open bookings at any time while `src/dashboard/constants.py` defines `LATE_CANCEL_HOURS = 24` for analytics. The UI warns users before confirming when a booking starts within 24 hours without inventing a blocking rule.
- **Accessibility & responsiveness:** Labelled inputs, keyboard `:focus-visible` outlines, colour + text status pills, and responsive `@media` rules so headings clear the mobile header bar and cards stack without horizontal overflow.

---

## Backend Permission Rules & Gaps (For Group Discussion)

1. **Why the Students tab is Admin-only right now (`src/services/auth_service.py`):**
   - `require_can_view_users(user)` calls `require_admin(user, "view the user list")` — blocks `staff` from searching or listing students.
   - `check_change_booking(user, booking)` checks `if not is_admin(user) and booking["user_id"] != user["id"]` — blocks `staff` from rescheduling or cancelling a student's booking.
   - `booking_owner(user, requested_user_id)` checks `if not is_admin(user)` — blocks `staff` from creating a booking on a student's behalf.
   - **What would need to change in the backend to allow `staff` access:** Update those three checks in `src/services/auth_service.py` (and their corresponding tests in `tests/test_auth_service.py`) to permit `staff` alongside `admin` when viewing/managing student accounts (for example, adding a `can_manage_students(user)` helper for `role in ("staff", "admin")`, while keeping permanent `delete_booking` restricted to `admin`).
2. **Per-student activity analytics (`My activity`):**
   - `src/dashboard/analytics.py` aggregates campus-wide metrics without a `user_id` filter, and `booking_service.list_bookings` caps results at `limit=200`. Because backend/teammate files were kept untouched, `student_portal/queries.py` implements parameterised, session-scoped read-only SQL aggregations (`student_activity_summary`, `student_activity_by_resource`, `student_activity_weekly`).

---

## AI Assistance

The following files for BookMySpace (`student_portal/`) were created and verified with AI assistance (Antigravity) using a test-driven workflow (tests committed before implementation):
- **Tests:** `tests/test_student_login.py`, `tests/test_student_bookings.py`, `tests/test_student_availability.py`, `tests/test_admin_students.py`, `tests/test_student_activity.py`.
- **Application code:** `student_portal/app.py`, `constants.py`, `db.py`, `session.py`, `queries.py`, `actions.py`, `styles.py`, `login.py`, `sidebar.py`, `roles/` (`__init__.py`, `student.py`, `staff.py`, `admin.py`), and `views/` (`home.py`, `my_bookings.py`, `availability.py`, `my_activity.py`, `students.py`).
- **Documentation:** `docs/student_portal.md`.
