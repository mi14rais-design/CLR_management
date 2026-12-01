"""Small helpers that turn numbers and dates into the text shown on screen,
so every page formats things the same way."""
import math

from src.dashboard.constants import HEAT_RAMP


# Whole number with thousands separators, e.g. 1090 -> "1,090".
def count(value):
    return f"{round(value):,}"


# Percentage to 1 decimal place, keeping the .0 (31.0%, not 31%).
# None means there was nothing to divide by, so it shows "n/a".
def pct(value):
    return "n/a" if value is None else f"{value:,.1f}%"


# Hours to 1 decimal place, again keeping the .0, e.g. 283 -> "283.0".
def hours(value):
    return f"{value:,.1f}"


# Short date like "5 Oct" (no leading zero on the day).
def short_date(d):
    return f"{d.day} {d:%b}"


# Date with the year, like "13 Dec 2026".
def long_date(d):
    return f"{d.day} {d:%b %Y}"


# Label for a day button on the timeline, e.g. "Mon 30 Nov".
def day_button(d):
    return f"{d:%a} {d.day} {d:%b}"


# Date and time for the "Now" legend on the timeline, e.g. "Tue 1 Dec, 19:24".
def now_label(dt):
    return f"{dt:%a} {dt.day} {dt:%b}, {dt:%H:%M}"


# Rounds up to the next multiple of `step`, e.g. (31.1, 5) -> 35.
# Never goes below one step, so a chart scale can't end up as 0.
def round_up(value, step):
    return max(step, math.ceil(value / step) * step)


# The four y-axis gridlines on the weekly chart: 0 plus three equal steps.
# The step is a third of the peak rounded to the nearest 10 (128 -> 40),
# so the top line sits just under the highest point.
def axis_steps(peak):
    step = max(10, round(peak / 3 / 10) * 10)
    return [0, step, step * 2, step * 3]


# Which of the 7 heatmap colours (0 = empty, 6 = darkest) a cell gets,
# based on how close it is to the busiest cell.
def heat_step(value, peak):
    if not value or not peak:
        return 0
    return min(len(HEAT_RAMP) - 1, 1 + math.floor(value / peak * 6))


# Initials for the sidebar avatar, from the first and last word of the name.
def initials(name):
    words = name.split()
    return (words[0][0] + words[-1][0]).upper() if words else "?"


# "1 person" or "4 people", for the timeline pop-up.
def people(n):
    return "1 person" if n == 1 else f"{n} people"
