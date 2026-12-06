# CLR Management

A booking system for the **Campus Learning Resources (CLR)**: study rooms, computer labs, equipment
loans, support sessions and group spaces. Students and staff book these resources, and staff and
admins can see how they're being used.

There are three ways to use it:

| | What it is | Who it's for |
|---|---|---|
| **Command line (CLI)** | Type commands in a terminal to log in, find free rooms, and make, change or cancel bookings | Everyone (students, staff, admins) |
| **CLR Portal** | A web page to log in, find free resources, book, reschedule or cancel, and see your own activity (admins can also manage students' bookings). Start it with `streamlit run student_portal/app.py`; full guide in [docs/student_portal.md](docs/student_portal.md). Staff and admins get a sidebar link to the analytics dashboard | Everyone (students, staff, admins) |
| **Analytics dashboard** | A web page with charts showing how busy each resource is, when people book, cancellations, no-shows and more | Staff and admins only |

All three talk to the same **PostgreSQL** database, so a booking made in one shows up in the others straight away.

---

## Contents

1. [What you need](#1-what-you-need)
2. [Setting it up (first time only)](#2-setting-it-up-first-time-only)
3. [Demo login details](#3-demo-login-details)
4. [Who can do what](#4-who-can-do-what)
5. [Using the command line](#5-using-the-command-line)
6. [Using the analytics dashboard](#6-using-the-analytics-dashboard)
7. [Resetting or refreshing the demo data](#7-resetting-or-refreshing-the-demo-data)
8. [Running the tests](#8-running-the-tests)
9. [How the project is organised](#9-how-the-project-is-organised)
10. [Troubleshooting](#10-troubleshooting)

---

## 1. What you need

- **Python 3.10 or newer.** Check with `python3 --version`.
- **PostgreSQL**, the database. On a Mac: `brew install postgresql@16` then `brew services start postgresql@16`.
- A terminal. VS Code's built-in one (**Ctrl + `**) is fine.

---

## 2. Setting it up (first time only)

Run all of these from inside the project folder (`CLR_management`).

**Step 1: Make a virtual environment.** This is a private box for the project's Python packages, so
they don't clash with anything else on your computer.

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

Your prompt should now start with `(.venv)`. **Run the `source` line again every time you open a new
terminal**; everything below assumes the venv is switched on.

**Step 2: Install the packages.**

```bash
pip install -r requirements.txt
```

**Step 3: Create an empty database** called `clr`.

```bash
createdb clr
```

(If `createdb` isn't found, open `psql` and run `CREATE DATABASE clr;` instead.)

**Step 4: Create a `.env` file** in the project folder. It tells the app where the database is.
It is never committed to git, so each person makes their own.

```
DATABASE_URL=postgresql://YOUR_DB_USER:YOUR_DB_PASSWORD@localhost:5432/clr
SECRET_KEY=any-long-random-text
```

- `DATABASE_URL` is the address of your database. Swap in your own PostgreSQL username and password
  (on a Mac with Homebrew it's often just your Mac username with no password:
  `postgresql://yourname@localhost:5432/clr`).
- `SECRET_KEY` is used to sign your CLI login so nobody can fake it. Any long random text works.
- `ANALYTICS_URL` (optional) is where the analytics dashboard runs, for the **Analytics dashboard**
  link that staff and admins see in the CLR Portal's sidebar. It defaults to `http://localhost:8502`,
  which matches `streamlit run src/dashboard/app.py --server.port 8502`.

**Step 5: Build the tables and load the demo data.**

```bash
python -m src.cli init-db --seed --yes
```

This creates all the tables and fills them with realistic sample data: 40 people, 14 resources and
about 1,100 bookings across a 10-week term. **It wipes anything already in the database**, so only
run it when you want a fresh start.

**Step 6: Check it worked.**

```bash
python -m src.cli login s1000001       # password: Demo@2026
python -m src.cli whoami
```

You should see `Alex Morgan (s1000001), role: admin`. You're ready to go.

---

## 3. Demo login details

Every demo account uses the same password: **`Demo@2026`**. You can log in with either the
university ID or the email address.

| Role | University ID | Email | Name |
|---|---|---|---|
| Admin | `s1000001` | alex.morgan@uni.example.ac.uk | Alex Morgan |
| Staff | `s1000002` | jordan.ellis@uni.example.ac.uk | Jordan Ellis |
| Staff | `s1000003` | sam.okoro@uni.example.ac.uk | Sam Okoro |
| Staff | `s1000004` | priya.nair@uni.example.ac.uk | Dr Priya Nair |
| Student | `u2600001` | aisha.ahmed.1@student.example.ac.uk | Aisha Ahmed |

There are 36 students in total (`u2600001` to `u2600036`), spread across six courses.

> These are made-up demo accounts. Change the passwords before using the system with real people.

---

## 4. Who can do what

| Action | Student | Staff | Admin |
|---|:-:|:-:|:-:|
| See resources, free slots and availability | ✓ | ✓ | ✓ |
| See bookings | own only | everyone's | everyone's |
| Make a booking or join a waiting list | for themselves | for themselves | for anyone |
| See waiting lists | own entries | everyone's | everyone's |
| Change or cancel a booking | own only | own only | any |
| Approve or reject a pending booking | | | ✓ |
| See the list of users | | | ✓ |
| Set any booking status (e.g. mark a no-show) | | | ✓ |
| Permanently delete a booking | | | ✓ |
| Open the analytics dashboard | | ✓ | ✓ |

Students and staff "remove" a booking by **cancelling** it, which keeps a record. Only admins can
delete one for good.

**Booking rules** (the system checks these for you):

- Resources are open **08:00 to 21:00**, every day.
- A booking starts and ends on the **same day** and lasts **at most 4 hours**.
- You can't book a time that has already passed.
- Two bookings can't overlap on the same resource.
- The number of attendees must fit the resource's capacity.
- **Equipment needs approval for students.** A student's equipment booking starts as `pending`
  and holds the slot until an **admin** approves it (it becomes `confirmed`) or rejects it (it
  becomes `cancelled`). If a student changes an approved equipment booking, it goes back to
  `pending`. Staff and admin equipment bookings are confirmed straight away, and so is a booking an
  admin makes or changes for a student (the admin is the approver).
- **Waiting list.** If the slot you want is taken, you can join its waiting list (status
  `waitlisted`). A waiting-list entry doesn't hold the slot. When the slot frees up (the booking is
  cancelled, rejected, deleted or moved to another time), the person who has waited longest is moved
  off the list automatically and their entry becomes a booking (`pending` if it needs approval,
  otherwise `confirmed`). Anyone whose time still doesn't fit keeps their place in the queue. Entries
  for times that have already started are not moved off the list.

---

## 5. Using the command line

Every command starts with `python -m src.cli`. Add `--help` to any command to see its options,
e.g. `python -m src.cli book --help`.

### Logging in and out

```bash
python -m src.cli login u2600001     # asks for your password (nothing shows as you type)
python -m src.cli whoami             # who am I logged in as?
python -m src.cli logout
```

A login lasts **8 hours**. You stay logged in between commands, so you only do this once per session.

### Finding a resource

```bash
python -m src.cli resources                         # list every resource
python -m src.cli resources --type study_room       # only one type
python -m src.cli resources --all                   # include retired resources
python -m src.cli resource 4                        # details of resource number 4
```

Resource types: `study_room`, `computer_lab`, `equipment`, `support_session`, `group_space`.

### Finding a free time

```bash
python -m src.cli slots 4 --date 2026-12-02         # free times for resource 4 that day
python -m src.cli available --start 2026-12-02 10:00 --end 2026-12-02 12:00
python -m src.cli available --start 2026-12-02 10:00 --end 2026-12-02 12:00 --type study_room --min-capacity 4
```

`slots` shows the gaps in one resource's day; `available` shows which resources are free for a whole time window.

### Making and managing bookings

```bash
# Book resource 4 from 10:00 to 11:00, for 3 people
python -m src.cli book --resource 4 --start 2026-12-02 10:00 --end 2026-12-02 11:00 --attendees 3 --reason "Group revision"

python -m src.cli bookings                          # your bookings, newest first
python -m src.cli bookings --status confirmed --from 2026-12-01 --to 2026-12-07
python -m src.cli booking 812                       # details of booking 812

python -m src.cli update 812 --end "2026-12-02 11:30"   # change end time (or --start / --attendees)
python -m src.cli cancel 812
```

### Waiting lists

```bash
# If the slot is taken, join its waiting list instead of getting an error
python -m src.cli book --resource 1 --start 2026-12-13 15:00 --end 2026-12-13 16:00 --waitlist

python -m src.cli waitlist                          # your waiting-list entries and your place in each queue
python -m src.cli waitlist --resource 1 --date 2026-12-13
python -m src.cli bookings --status waitlisted
python -m src.cli cancel 1091                       # leave a waiting list
```

`book --waitlist` makes a normal booking if the slot is free. In `bookings`, a waiting-list entry shows
as e.g. `waitlisted #2`, meaning one person is ahead of you. When someone's cancellation frees the slot,
the command that freed it prints who was moved off the waiting list.

### Approving bookings (admin only)

```bash
python -m src.cli bookings --status pending         # requests waiting for approval
python -m src.cli approve 954                       # confirm it
python -m src.cli reject 954                        # turn it down (cancelled; the slot goes to the waiting list)
```

Dates can be written as `2026-12-02`, `02/12/2026`, `02-12-2026` or `02.12.2026`, and times as
`10:00`, `10.00` or `1000`.

### Admin-only commands

```bash
python -m src.cli users                       # everyone in the system
python -m src.cli users --role staff
python -m src.cli bookings --user 5           # one person's bookings (staff can do this too)
python -m src.cli book --user 5 --resource 4 --start 2026-12-02 14:00 --end 2026-12-02 15:00   # book for someone else
python -m src.cli status 812 no_show          # set any status
python -m src.cli delete 812 --yes            # delete for good (can't be undone)
```

Booking statuses: `pending` (holds the slot, waiting for approval), `confirmed`, `cancelled`,
`completed`, `no_show`, `waitlisted` (in the queue for a taken slot; doesn't hold it). `status` can't set
`waitlisted`: entries join a waiting list only through `book --waitlist`.

---

## 6. Using the analytics dashboard

**Start it:**

```bash
streamlit run src/dashboard/app.py
```

Your browser should open at **http://localhost:8501**. If it doesn't, open that link yourself. To
stop the dashboard, press **Ctrl + C** in the terminal.

**Log in** with a staff or admin account from [section 3](#3-demo-login-details), e.g. `s1000001` /
`Demo@2026`. Students who try get the message *"Only staff and admins can view analytics."*

> Refreshing the browser page logs you out (each browser tab is its own session). Use the links in
> the sidebar to move around instead.

### The sidebar (on every page)

- Who you're logged in as.
- Links to the **Overview** and **Resources** pages.
- **Date range**: pick the "from" and "to" dates. Every number on the page updates to match.
  By default it covers the whole term.
- **Download data (CSV)**: a spreadsheet of every booking in the date range. It has no names in it,
  so it's safe to share.
- **Log out**.

### Overview page

| Section | What it tells you |
|---|---|
| Headline figures | Total bookings, hours booked, cancellation rate (and how many were last-minute), no-show rate, and how many people booked |
| Most booked resources | The 8 busiest resources |
| Weekly bookings | Bookings and cancellations week by week; the shaded band marks reading week |
| Peak booking times | A grid of day x hour; darker squares are busier times |
| Utilisation of opening hours | How much of each resource's open time was actually booked (busiest 6 and quietest 2) |
| Bookings per student by course | Whether some courses use the CLR much less than others; orange bars are under half the average |

Cancelled bookings are left out of the figures unless a label says otherwise. Waiting-list entries are
requests, not bookings, so they are never counted (or included in the CSV).

### Resources page

1. Click a resource button at the top (the busiest one is picked for you to start with).
2. See its figures: bookings, hours, utilisation, no-show rate, average group size and its busiest time.
3. **Bookings per week** shows how demand changed over the term.
4. **Day timeline**: pick a day (Monday to Friday of this week) to see that day's bookings as bars.
   **Hover** over a bar to see who booked it, or **click** it to keep the details open.
   The red line shows the current time when you're looking at today.

The dashboard only ever *reads* the database; it can't change or delete anything.

---

## 7. Resetting or refreshing the demo data

The demo data is built around a date, so the term always looks "current". To rebuild it around
today (or a chosen day):

```bash
python scripts/generate_seed.py                       # based on today
python scripts/generate_seed.py --today 2026-12-01    # based on a chosen day
python -m src.cli seed-db --yes                       # load it (replaces all data)
```

To wipe everything and rebuild the tables from scratch: `python -m src.cli init-db --seed --yes`.
Both commands delete data, so without `--yes` they only tell you what they would do. They don't need
a login (on a brand-new database there are no accounts to log in with yet).

> **After pulling the waiting-list change** run `python -m src.cli init-db --seed --yes` once. It adds the
> `waitlisted` status and the waiting-list rules to the tables. `seed-db` alone isn't enough, and the
> tests fail until you do this.

---

## 8. Running the tests

```bash
python -m pytest
```

The tests use your real `clr` database but **undo every change** when they finish, so your data is
left exactly as it was. (`tests/test_booking_race.py` has to save a few `TEST-RACE` rows so that
separate connections can see them, and deletes them again when each test ends.) The dashboard tests expect the demo data generated for 1 December 2026
(`python scripts/generate_seed.py --today 2026-12-01`, then `python -m src.cli seed-db --yes`).

---

## 9. How the project is organised

```
CLR_management/
├── src/
│   ├── cli.py                 the command-line tool
│   ├── schema.sql             the database tables and rules
│   ├── seed.sql               the demo data (made by scripts/generate_seed.py)
│   ├── db.py                  building the tables and loading the demo data (init-db / seed-db)
│   ├── config.py              DATABASE_URL and other settings from .env
│   ├── constants.py           opening hours, max booking length, roles, statuses
│   ├── services/              the actual logic, shared by the CLI and dashboard
│   │   ├── auth_service.py        logins and the "who can do what" rules
│   │   ├── booking_service.py     making, changing and cancelling bookings
│   │   └── resource_service.py    resources
│   └── dashboard/             the analytics website
│       ├── app.py                 start here: login, then the pages
│       ├── analytics.py           every number on the dashboard (all the SQL)
│       ├── views/                 the Overview and Resources pages
│       ├── roles/                 which pages each role sees (admin.py, staff.py)
│       ├── charts.py              how the charts and panels are drawn
│       └── sidebar.py, login.py, session.py, db.py, format.py, constants.py
├── scripts/generate_seed.py   builds the demo data
├── tests/                     automated tests
├── .streamlit/config.toml     dashboard colours
├── requirements.txt           Python packages
└── .env                       your database address and secret key (not in git)
```

**Adding a dashboard page:** create a file in `src/dashboard/views/`, then add it to
`src/dashboard/roles/admin.py` and/or `staff.py`. Each role has its own list, so admins and staff
can have different pages.

---

## 10. Troubleshooting

| Problem | Fix |
|---|---|
| `command not found: python` or packages missing | Switch on the venv: `source .venv/bin/activate` |
| `Cannot connect to PostgreSQL` / "Cannot reach the database" | Is PostgreSQL running? (`brew services start postgresql@16`). Is `DATABASE_URL` in `.env` right? |
| `Tables not found` | Run `python -m src.cli init-db --seed --yes` |
| CLI says "You are not logged in" | Run `python -m src.cli login <your ID>` (logins expire after 8 hours) |
| CLI says "Your session is invalid" | The `SECRET_KEY` in `.env` changed; just log in again |
| Dashboard keeps showing the login page | Refreshing logs you out; log in again and use the sidebar links |
| Dashboard numbers don't match the tests | Regenerate the demo data for 1 December 2026 (see [section 8](#8-running-the-tests)) |
