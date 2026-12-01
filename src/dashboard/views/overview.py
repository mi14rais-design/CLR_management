"""Overview page: headline figures, most booked, weekly trend, peak times, utilisation, fairness."""
import streamlit as st

from src.dashboard import analytics, charts, db, session
from src.dashboard import format as fmt
from src.dashboard.constants import BAD_RANGE, BLUE, ORANGE
from src.dashboard.roles import ROLE_PAGES
from src.dashboard.sidebar import sidebar

user = session.current_user()
conn = db.get_connection()
d_from, d_to, is_default = sidebar(user, ROLE_PAGES[user["role"]], current_title="Overview")

# 1. Header ("Term 1, " only while the full default range is selected)
st.title("Resource usage overview")
prefix = "Term 1, " if is_default else ""
st.caption(f"{prefix}{fmt.short_date(d_from)} to {fmt.long_date(d_to)} · cancelled bookings excluded unless stated")

# A reversed range shows an error in place of the page
if d_from > d_to:
    st.error(BAD_RANGE)
    st.stop()

# 2. Headline figures
h = analytics.headline(conn, d_from, d_to)
st.html(charts.figure_cards([
    ("Bookings", fmt.count(h["bookings"]), f'{fmt.count(h["made"])} made, {fmt.count(h["cancelled"])} cancelled'),
    ("Hours booked", fmt.hours(h["hours"]), f'Across {fmt.count(h["resources"])} resources'),
    ("Cancellation rate", fmt.pct(h["cancellation_rate"]), f'{fmt.count(h["late_cancelled"])} within 24 hours of start'),
    ("No-show rate", fmt.pct(h["no_show_rate"]), "Of finished bookings"),
    ("Users who booked", fmt.count(h["users"]), "Students and staff"),
]))

# 3. Most booked resources | Weekly bookings
stats = analytics.resource_stats(conn, d_from, d_to)
top = analytics.most_booked(stats)
top_scale = top[0]["bookings"] if top else 0
most_booked = charts.bar_list(
    [(r["name"] + ("" if r["is_active"] else " (retired)"), r["bookings"], fmt.count(r["bookings"]), BLUE) for r in top],
    top_scale, label_px=150,
)
weeks = analytics.weekly_trend(conn, d_from, d_to)
reading_week = analytics.reading_week_start(conn)
st.html(charts.two_columns(
    charts.panel("Most booked resources", most_booked),
    charts.panel("Weekly bookings", charts.weekly_line(weeks, reading_week), right=charts.line_legend()),
))

# 4. Peak booking times
grid = analytics.heatmap(conn, d_from, d_to)
peak = analytics.heatmap_peak(grid)
peak_text = f"peak {peak[0]} ({peak[1]} {peak[2]:02d}:00)" if peak else "peak None"
st.html(charts.panel(
    "Peak booking times", charts.heatmap(grid, peak[0] if peak else 0, analytics.DAY_NAMES),
    right=charts.header_note(f"Bookings by start hour · darker = busier · {peak_text}"),
))

# 5. Utilisation of opening hours | Bookings per student by course
util = analytics.utilisation_rows(stats)
util_scale = fmt.round_up(max([r["utilisation"] for r in util] + [0]), 5)
courses, average = analytics.course_fairness(conn, d_from, d_to)
fair_scale = fmt.round_up(max([r["per_student"] for r in courses] + [0]), 10)
fairness = charts.bar_list(
    [(r["code"], r["per_student"], f'{r["per_student"]:.1f}', ORANGE if r["per_student"] < average / 2 else BLUE)
     for r in courses],
    fair_scale, label_px=76, average=average,
)
st.html(charts.two_columns(
    charts.panel("Utilisation of opening hours", charts.utilisation_table(util, util_scale)),
    charts.panel("Bookings per student by course", fairness,
                 note=f"Dashed line: average of {average:.1f} bookings per student. Orange: under half the average."),
))
