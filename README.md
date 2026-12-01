# CLR Management

## Analytics dashboard

A Streamlit dashboard for staff and admins, reading live (read only) from the CLR PostgreSQL database.
It has two pages: **Overview** (headline figures, most booked resources, weekly trend, peak times,
utilisation, course fairness) and **Resources** (per-resource statistics, bookings per week and a day timeline).

### Run it

From the project root, with the virtual environment active and `DATABASE_URL` set in `.env`:

```bash
pip install -r requirements.txt
streamlit run src/dashboard/app.py
```

Open http://localhost:8501 and log in with a staff or admin university ID or email. Students are refused.
With the seed data every demo account uses the password `Demo@2026`, e.g. admin `s1000001` or staff
`jordan.ellis@uni.example.ac.uk`.

Refreshing the browser starts a new session, so you will need to log in again.

### Where things live

| Path | What it holds |
|------|---------------|
| `src/dashboard/app.py` | Entry point: login, then the logged-in role's pages |
| `src/dashboard/analytics.py` | Every SQL query, as pure functions (connection in, plain data out) |
| `src/dashboard/views/` | The pages (`overview.py`, `resources.py`); they only lay out and draw |
| `src/dashboard/roles/` | One page list per role; add a role-specific page to `admin.py` or `staff.py` |
| `src/dashboard/charts.py` | HTML and CSS for the panels and charts |
| `src/dashboard/constants.py` | Opening hours, reading week, colours and messages |
| `.streamlit/config.toml` | Theme |

### Run the tests

The tests use the real `clr` database but roll back every change. The expected values assume
seed data generated for 1 December 2026:

```bash
python scripts/generate_seed.py --today 2026-12-01   # only if the seed was generated for another day
flask --app src seed-db                              # replaces the data in the database
python -m pytest
```
