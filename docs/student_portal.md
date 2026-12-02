# CLR Student & Staff Portal

The **CLR Portal** (`student_portal/`) is the Streamlit frontend for students, staff, and admins to sign in and manage Campus Learning Resources (CLR) bookings. It shares the same PostgreSQL database, service layer (`src/services/`), and light visual theme (`.streamlit/config.toml`) as the group's **CLR Analytics** dashboard (`src/dashboard/`).

---

## How to run (Windows)

1. **Open PowerShell inside the project folder:**
   ```powershell
   cd C:\Users\satvi\OneDrive\Desktop\Set\CLR_management
   ```

2. **Activate the virtual environment:**
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks script activation, you can skip activation and call `.\.venv\Scripts\python.exe` directly as shown below.)*

3. **Start the CLR Portal app:**
   ```powershell
   .\.venv\Scripts\python.exe -m streamlit run student_portal/app.py
   ```
   *(Using `python.exe -m streamlit` works even when Windows Application Control blocks `.venv\Scripts\streamlit.exe`.)*

4. **Open in your browser:**
   - Visit **http://localhost:8501**

5. **Demo logins (password for every account: `Demo@2026`):**

   | Role | University ID | Email | Name |
   |---|---|---|---|
   | Student | `u2600001` | `aisha.ahmed.1@student.example.ac.uk` | Aisha Ahmed |
   | Staff | `s1000002` | `jordan.ellis@uni.example.ac.uk` | Jordan Ellis |
   | Admin | `s1000001` | `alex.morgan@uni.example.ac.uk` | Alex Morgan |

6. **How to stop the app:**
   - Click inside the PowerShell terminal running Streamlit and press **`Ctrl + C`**.

### Restarting PostgreSQL, venv, or seeding the database (if needed)
- **Check/start PostgreSQL 16 service** (run in an Administrator PowerShell if stopped):
  ```powershell
  Get-Service postgresql-x64-16
  Start-Service postgresql-x64-16
  ```
- **Re-seed the database with fresh demo data** (wipes existing rows first):
  ```powershell
  .\.venv\Scripts\python.exe -m flask --app src init-db --seed
  ```
- **Run the test suite:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest
  ```

---

## Design Decisions (Plain-English Summary for Q&A)

### Login Page & Session Handling
- **Same visual system as CLR Analytics:** Uses Streamlit and the existing `.streamlit/config.toml` palette (`#ffffff` main background, `#f0f2f6` 280px sidebar, `#31333f` text, `#ff4b4b` primary accent, `#257de0` focus/info blue) so the portal and analytics dashboard look like one unified product.
- **Reusing backend authentication (`src/services/auth_service.py`):** Instead of writing separate password logic, `student_portal/login.py` calls `auth_service.authenticate(conn, login_id, password)`. This checks the stored Werkzeug `scrypt` hash and returns the exact same error (`"Invalid university ID/email or password."`) whether the ID is unknown or the password is wrong, preventing account enumeration.
- **Session state & clean logout:** Authenticated user details (excluding `password_hash`) are kept in `st.session_state["user"]` via `student_portal/session.py`. Clicking **Log out** clears all user session keys while safely keeping or resetting the database connection.
- **Role-based routing (`student_portal/roles/`):** `student`, `staff`, and `admin` each have their own `PAGES` list passed to `st.navigation(..., position="hidden")`, matching the pattern in `src/dashboard/roles/`. Unknown roles are blocked safely.
- **Parameterised SQL & session scoping:** `student_portal/queries.py` uses `%s` parameterised queries only and fetches user profile data solely from `user["id"]` in the session.
- **Accessibility & mobile layout:** Inputs have explicit labels, interactive controls show a high-contrast `#257de0` keyboard focus ring, role badges combine colour with text, and responsive CSS prevents heading clipping behind Streamlit's narrow-screen header and wraps long emails inside cards.

---

## AI Assistance

The following files for the Login Page milestone were drafted and verified with AI assistance (Antigravity):
- `tests/test_student_login.py` — automated `pytest` / `AppTest` suite written first (TDD) covering empty input validation, valid student/staff/admin login by ID or email, uniform invalid-credential errors, role routing, logout, and database-down error handling.
- `student_portal/__init__.py`, `student_portal/app.py`, `student_portal/constants.py`, `student_portal/db.py`, `student_portal/session.py`, `student_portal/queries.py`, `student_portal/styles.py`, `student_portal/login.py`, `student_portal/sidebar.py`, `student_portal/roles/`, and `student_portal/views/home.py`.
- `docs/student_portal.md` — run instructions, plain-English design rationale, and AI disclosure.
