"""Resources page: pick one resource and see how it's being used.

There's a button for every active resource. Picking one shows its stats for the
sidebar date range, its bookings per week, and a timeline for a single day
where you can hover over (or click) a booking to see who made it.
"""
from datetime import datetime, timedelta
from html import escape

import streamlit as st
import streamlit.components.v1 as components

from src.dashboard import analytics, charts, db, session
from src.dashboard import format as fmt
from src.dashboard.constants import BAD_RANGE, OPENING_HOUR, TYPE_LABELS
from src.dashboard.roles import ROLE_PAGES
from src.dashboard.sidebar import sidebar

# Who's logged in, the shared database connection and the chosen dates
user = session.current_user()
conn = db.get_connection()
d_from, d_to, is_default = sidebar(user, ROLE_PAGES[user["role"]], current_title="Resources",
                                   date_label="Date range (statistics)")

# ---- 1. Header ----
st.title("Resources")
st.caption("Pick a resource to see its statistics and the bookings for a day")

# Wrong-way-round dates: show the error instead of the page
if d_from > d_to:
    st.error(BAD_RANGE)
    st.stop()

# ---- 2. Resource buttons ----
stats = analytics.resource_stats(conn, d_from, d_to)
buttons = analytics.button_resources(stats)
if not buttons:
    st.info("There are no active resources.")
    st.stop()

# Remember the chosen resource between reruns. On first load (or if the
# remembered one is no longer active) fall back to the most booked one.
if st.session_state.get("resource_id") not in {r["id"] for r in buttons}:
    st.session_state["resource_id"] = analytics.default_resource(stats)["id"]

# The CSS in charts.py turns this container into a wrapping grid of buttons
with st.container(key="res_grid", horizontal=True):
    for r in buttons:
        selected = r["id"] == st.session_state["resource_id"]
        # Bold name on the first line, type and booking count underneath
        label = f'**{r["name"]}**\n\n{TYPE_LABELS[r["resource_type"]]} · {fmt.count(r["bookings"])} bookings'
        # "primary" gives the selected button the red accent from the theme
        if st.button(label, key=f'res_{r["id"]}', type="primary" if selected else "secondary"):
            st.session_state["resource_id"] = r["id"]
            st.rerun()

res = next(r for r in buttons if r["id"] == st.session_state["resource_id"])

# ---- 3. The selected resource: name, details and six cards ----
type_label = TYPE_LABELS[res["resource_type"]]
st.html(
    f'<div class="clr-res-name">{escape(res["name"])}</div>'
    f'<div class="clr-res-sub">{type_label} · capacity {res["capacity"]} · '
    f'{escape(res["location"] or "")} · {escape(res["dept"])}</div>'
)
slot = analytics.busiest_slot(conn, d_from, d_to, resource_id=res["id"])
# For single-person resources a "% of seats" figure isn't very useful, so say so instead
seats = "Single-user resource" if res["capacity"] == 1 else f'{round(res["seats_filled"])}% of seats'
st.html(charts.figure_cards([
    ("Bookings", fmt.count(res["bookings"]), f'{fmt.count(res["cancelled"])} cancelled'),
    ("Hours booked", fmt.hours(res["hours"]), "Across the term" if is_default else "In the selected period"),
    ("Utilisation", fmt.pct(res["utilisation"]), "Of 08:00 to 21:00 opening hours"),
    ("No-show rate", fmt.pct(res["no_show_rate"]), "Of finished bookings"),
    ("Average group", f'{res["avg_group"]:.1f} / {res["capacity"]}', seats),
    ("Busiest slot", f"{slot[0]} {slot[1]:02d}:00" if slot else "None", "Most common start"),
], min_px=150, value_px=26, pad_px=14))

# ---- 4. Bookings per week ----
weeks = analytics.weekly_trend(conn, d_from, d_to, resource_id=res["id"])
span = f'w/c {fmt.short_date(weeks[0]["week_start"])} to {fmt.short_date(weeks[-1]["week_start"])}'
st.html(charts.panel(
    "Bookings per week", charts.week_bars(weeks, analytics.reading_week_start(conn)),
    right=charts.header_note(f"Cancelled excluded · {span}"),
))

# ---- 5. Day timeline ----
# The day buttons cover Monday to Friday of this week. At the weekend that
# week is over, so jump ahead and show next week instead.
now = datetime.now()
today = now.date()
monday = today - timedelta(days=today.weekday())
if today.weekday() >= 5:
    monday += timedelta(weeks=1)
days = [monday + timedelta(days=i) for i in range(5)]

# Start on today if it's a weekday, otherwise on the Monday
if st.session_state.get("timeline_day") not in days:
    st.session_state["timeline_day"] = today if today in days else monday

with st.container(border=True, key="timeline_panel"):
    # Title on the left, the five day buttons on the right
    head_left, head_right = st.columns([1, 2], vertical_alignment="center")
    head_left.html('<div class="clr-panel-title">Day timeline</div>')
    with head_right.container(key="day_row", horizontal=True):
        for i, d in enumerate(days):
            if st.button(fmt.day_button(d), key=f"day_{i}"):
                st.session_state["timeline_day"] = d
                st.rerun()
    day = st.session_state["timeline_day"]
    # Colour the selected day's button dark (its key tells us which one it is)
    st.html(f'<style>.st-key-day_{days.index(day)} button {{ background:#31333f; color:#fff; border-color:#31333f; }}</style>')
    st.markdown('<span style="font-size:14px;color:#5c5f6b">Hover over or click a booking to see who booked it.</span>',
                unsafe_allow_html=True)

    bookings = analytics.day_timeline(conn, res["id"], day)
    if not bookings:
        st.html('<div class="clr-empty">No bookings for this resource on this day.</div>')

    # The red "now" line is only drawn on today's timeline
    is_today = day == today
    now_minute = (now.hour - OPENING_HOUR) * 60 + now.minute if is_today else None
    # components.html (rather than st.html) because the pop-up needs JavaScript
    components.html(
        charts.timeline(bookings, now_minute, fmt.now_label(now) if is_today else ""),
        height=130,
    )
