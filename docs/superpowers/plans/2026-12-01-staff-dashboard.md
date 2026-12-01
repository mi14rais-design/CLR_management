# Role-based Dashboard (Admin shell) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An empty admin Streamlit dashboard, with staff/student placeholders that fall back to the CLI, and a single `current_user()` seam for a future UI login.

**Architecture:** `app.py` asks `session.current_user()` who is logged in, looks up that role's `PAGES` list in `roles/`, and runs `st.navigation` on it. An empty list means "no dashboard yet, use the CLI".

**Tech Stack:** Python 3.12, Streamlit (>=1.40; `st.navigation`, `AppTest`), psycopg 3, pytest.

**Spec:** `docs/superpowers/specs/2026-12-01-staff-dashboard-design.md`

## Global Constraints

- Run: `streamlit run src/dashboard/app.py` from the project root.
- Only `admin` has pages now; `staff` and `student` have `PAGES = []`.
- Exact messages:
  - Not logged in: `You are not logged in. Run `python -m src.cli login <id>` then reload.`
  - No dashboard: `There is no {role} dashboard yet. Use the CLI: `python -m src.cli --help`.`
- Placeholder text in each analytics section: `Analytics coming soon`.
- No analytics queries, no UI login, no changes to `auth_service` or `cli.py`.
- DB-backed tests use the `database_ready` fixture and never commit.

## Review Focus

- Expired/invalid/missing CLI session → treated as not logged in, no traceback (Task 1 test).
- Account deleted after login (session points at missing user) → not logged in (Task 1 test).
- Staff and student with valid sessions → CLI fallback message, no exception (Task 2 test).
- Admin dashboard renders with no data in the DB queried (it queries nothing) (Task 2 test).

---

### Task 1: `current_user()` seam and `connect()` helper

**Files:**
- Modify: `requirements.txt` (add `streamlit>=1.40` above `-e .`); run `.venv/bin/pip install -r requirements.txt`
- Create: `src/dashboard/__init__.py` (empty), `src/dashboard/session.py`, `src/dashboard/db.py`
- Test: `tests/test_dashboard_session.py`

**Interfaces:**
- Produces:
  - `session.current_user() -> dict | None` — public user dict (as `auth_service.get_user` returns) or None. Calls `src.cli.session_user_id()` and `auth_service.get_user(conn, id)` using `db.connect()`. Catches `AuthenticationError` and `NotFoundError` (from `src.errors`) and returns None. Must call `load_dotenv()` first so `SECRET_KEY`/`DATABASE_URL` match the CLI's.
  - `db.connect() -> psycopg.Connection` — dict rows, `DATABASE_URL` or `src.DEFAULT_DATABASE_URL`.

- [ ] **Step 1: Write failing tests.** Use `monkeypatch.setattr(cli, "SESSION_FILE", tmp_path / "s.json")` and `database_ready`.

```python
def test_no_session_returns_none(database_ready, monkeypatch, tmp_path): ...   # file absent -> None
def test_valid_admin_session_returns_user(database_ready, monkeypatch, tmp_path):
    # look up university_id 's1000001' id, cli.save_session(id)
    assert session.current_user()["role"] == "admin"
    assert "password_hash" not in session.current_user()
def test_expired_session_returns_none(...)    # write file with expires in the past -> None
def test_tampered_session_returns_none(...)   # change user_id in the file, keep old sig -> None
def test_session_for_missing_user_returns_none(...)  # cli.save_session(999999) -> None
```
- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_dashboard_session.py` — expect FAIL (module missing).
- [ ] **Step 3:** Implement `db.connect` and `session.current_user` as specified.
- [ ] **Step 4:** Re-run — expect 5 passed.
- [ ] **Step 5: Commit** — `git add requirements.txt src/dashboard tests/test_dashboard_session.py && git commit -m "Add dashboard session seam"`

---

### Task 2: Role registry, app shell and empty admin page

**Files:**
- Create: `src/dashboard/roles/__init__.py` (exports `ROLE_PAGES: dict[str, list]` = `{"admin": admin.PAGES, "staff": staff.PAGES, "student": student.PAGES}`)
- Create: `src/dashboard/roles/admin.py` (`PAGES = [st.Page("admin_pages/overview.py", title="Dashboard", icon=":material/dashboard:", default=True)]`; path relative to the entry script's directory is NOT valid, so use the path relative to the project root, e.g. `"src/dashboard/roles/admin_pages/overview.py"`; add a comment showing how to add a future page)
- Create: `src/dashboard/roles/staff.py`, `src/dashboard/roles/student.py` (each `PAGES = []` with a one-line comment: "no dashboard yet; falls back to the CLI")
- Create: `src/dashboard/roles/admin_pages/overview.py`
- Create: `src/dashboard/app.py`
- Test: `tests/test_dashboard_app.py`

**Interfaces:**
- Consumes: `session.current_user()` (Task 1). `app.py` must call it as `session.current_user()` (module attribute, not `from ... import`) so tests can monkeypatch it.
- `app.py`: `st.set_page_config(page_title="CLR Dashboard", layout="wide")`; user None → `st.info(NOT_LOGGED_IN)`; `ROLE_PAGES[user["role"]]` empty → `st.info(NO_DASHBOARD.format(role=...))`; else sidebar `st.sidebar.write(f"{full_name} ({role})")` then `st.navigation(pages).run()`. Define `NOT_LOGGED_IN` / `NO_DASHBOARD` constants with the exact messages from Global Constraints.
- `overview.py`: `st.title("Admin dashboard")`, `st.caption(f"Welcome, {name}")` (user from `session.current_user()`), then columns/containers labelled `Bookings`, `Resource utilisation`, `Insights`, each with `st.info("Analytics coming soon")`.

- [ ] **Step 1: Write failing tests** with `AppTest.from_file("src/dashboard/app.py", default_timeout=10)` and `monkeypatch.setattr("src.dashboard.session.current_user", lambda: user)` (fake user dicts, no DB needed):

```python
def test_not_logged_in_message(monkeypatch):      # current_user -> None; at.info[0].value == NOT_LOGGED_IN
def test_admin_sees_empty_dashboard(monkeypatch): # title "Admin dashboard"; 3 infos "Analytics coming soon"; no exception
@pytest.mark.parametrize("role", ["staff", "student"])
def test_other_roles_fall_back_to_cli(monkeypatch, role):  # info == NO_DASHBOARD.format(role=role); no exception
```
- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_dashboard_app.py` — expect FAIL.
- [ ] **Step 3:** Implement the files above.
- [ ] **Step 4:** Run `.venv/bin/python -m pytest` — expect all pass (143 existing + new).
- [ ] **Step 5:** Smoke run: log in with `python -m src.cli login s1000001 --password 'Demo@2026'`, then `.venv/bin/streamlit run src/dashboard/app.py --server.headless true` serves on :8501 without errors (stop it after).
- [ ] **Step 6: Commit** — `git add src/dashboard tests/test_dashboard_app.py docs/superpowers && git commit -m "Add empty admin dashboard with role placeholders"`

## How a UI login plugs in later
Replace the body of `session.current_user()` to read `st.session_state["user"]` (set by a login page that calls `auth_service.authenticate`). Nothing else changes.
