"""Turning numbers and dates into the text the dashboard shows."""
import math

from src.dashboard.constants import HEAT_RAMP


# A whole number with thousands separators: 1090 -> "1,090".
def count(value):
    return f"{round(value):,}"


# A percentage to 1 dp, keeping a trailing .0; None (denominator 0) -> "n/a".
def pct(value):
    return "n/a" if value is None else f"{value:,.1f}%"


# Hours to 1 dp, keeping a trailing .0: 283 -> "283.0".
def hours(value):
    return f"{value:,.1f}"


# "5 Oct": day without a leading zero, short month.
def short_date(d):
    return f"{d.day} {d:%b}"


# "13 Dec 2026".
def long_date(d):
    return f"{d.day} {d:%b %Y}"


# "Mon 30 Nov", the label on a day-timeline button.
def day_button(d):
    return f"{d:%a} {d.day} {d:%b}"


# "Tue 1 Dec, 19:24", used in the timeline's "Now" legend.
def now_label(dt):
    return f"{dt:%a} {dt.day} {dt:%b}, {dt:%H:%M}"


# Round up to the next multiple of step (at least one step): 31.1, 5 -> 35.
def round_up(value, step):
    return max(step, math.ceil(value / step) * step)


# Y-axis gridlines for the weekly chart: 0 and three equal steps.
def axis_steps(peak):
    # The step is peak / 3 rounded to the nearest 10 (never below 10)
    step = max(10, round(peak / 3 / 10) * 10)
    return [0, step, step * 2, step * 3]


# The heatmap colour step (0 to 6) for one cell.
def heat_step(value, peak):
    if not value or not peak:
        return 0
    return min(len(HEAT_RAMP) - 1, 1 + math.floor(value / peak * 6))


# Initials for the user card: the first letters of the first and last words.
def initials(name):
    words = name.split()
    return (words[0][0] + words[-1][0]).upper() if words else "?"


# "1 person" or "4 people".
def people(n):
    return "1 person" if n == 1 else f"{n} people"
