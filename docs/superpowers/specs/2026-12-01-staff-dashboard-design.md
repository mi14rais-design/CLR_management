# Role-based Streamlit Dashboard — Design (short)

Revised: 2026-12-01 (supersedes the earlier "staff/admin with UI login" version)

## Intent
A browser dashboard per role (admin, staff, student). Only the **admin** dashboard is built
now, and it is an empty shell where analytics will be presented later. Staff and student get
empty placeholders; a role without a dashboard is told to use the CLI. There is no UI login
yet, so the dashboard must be set up so a login page can be added later with one small change.

## Goals / non-goals
- Goal: admin dashboard with a main (empty) page, ready for future pages (booking editing etc.).
- Goal: per-role registry; staff and student placeholders that fall back to the CLI.
- Goal: one "who is logged in?" seam, so adding a UI login later touches one function.
- Non-goal: UI login, analytics, charts, queries, booking editing, staff/student dashboards.
- Anti-goal: dashboard code that trusts anything not signed (e.g. a user id in the URL).

## Approaches considered
1. **Role registry + single `current_user()` seam (chosen).** Today `current_user()` reads the
   signed CLI login session (log in with the CLI, then open the dashboard). A future UI login
   replaces only that function's body (e.g. read `st.session_state`).
2. Dashboard-only fake/hard-coded admin — easy, but nothing to swap later and unsafe. Rejected.
3. Build the UI login now — explicitly out of scope.

## Design
- Run: `streamlit run src/dashboard/app.py` from the project root; `streamlit>=1.40` added to
  `requirements.txt`.
- `src/dashboard/session.py`: `current_user() -> dict | None`. Reads the signed CLI session
  (`src.cli.session_user_id()` + `auth_service.get_user`); returns None when not logged in,
  expired or invalid.
- `src/dashboard/db.py`: `connect()` helper for future data pages.
- `src/dashboard/roles/admin.py`: `PAGES` = admin pages (just `overview` now).
  `roles/staff.py` and `roles/student.py`: `PAGES = []` placeholders.
- `src/dashboard/app.py`: user = `current_user()`. None → "You are not logged in. Run
  `python -m src.cli login <id>` then reload." Role with empty `PAGES` → "There is no
  {role} dashboard yet. Use the CLI: `python -m src.cli --help`." Otherwise sidebar
  "{name} ({role})" and `st.navigation(PAGES).run()`.
- `roles/admin_pages/overview.py` (path inside the package): title "Admin dashboard",
  "Welcome, {name}", three labelled empty sections (Bookings, Resource utilisation,
  Insights), each "Analytics coming soon".
- Tests: `current_user()` with/without a session; app shows not-logged-in, admin dashboard,
  and CLI fallback for staff and student.

## Calls I made (change if wrong)
- Dashboard opens separately from the CLI login (CLI login does not auto-launch it).
- No logout button in the dashboard (logout stays `python -m src.cli logout`).
