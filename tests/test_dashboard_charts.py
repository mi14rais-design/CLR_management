"""The HTML the charts produce: escaping, colours, scales and the reading week."""
from datetime import date, datetime

from src.dashboard import charts
from src.dashboard.constants import BLUE, LIGHT_BLUE, ORANGE


def booking(**kw):
    row = {"start_at": datetime(2026, 12, 2, 17), "end_at": datetime(2026, 12, 2, 20), "status": "confirmed",
           "attendees": 5, "reason": "Exam revision", "full_name": "Chloe Okafor", "group_label": "MSC-AAI"}
    row.update(kw)
    return row


def test_timeline_escapes_names_and_reasons():
    html = charts.timeline([booking(full_name='<img src=x onerror=alert(1)>', reason='say "hi" & <b>')])
    assert "<img src=x" not in html and "&lt;img src=x onerror=alert(1)&gt;" in html
    assert 'data-reason="say &quot;hi&quot; &amp; &lt;b&gt;"' in html


def test_timeline_bar_position_and_late_flag():
    html = charts.timeline([booking()])            # 17:00 to 20:00 of a 08:00 to 21:00 day
    assert "left:69.2308%;width:23.0769%" in html
    assert 'data-late="1"' in html                 # starts after 65% of the day, so the pop-up aligns right


def test_timeline_now_line_only_when_given():
    assert 'class="now"' not in charts.timeline([booking()])
    html = charts.timeline([booking()], now_minute=12 * 60, now_text="Tue 1 Dec, 20:00")
    assert 'class="now"' in html and "Now (Tue 1 Dec, 20:00)" in html


def test_bar_list_colours_and_average_line():
    html = charts.bar_list([("BSC-CS", 29.8, "29.8", BLUE), ("MENG-ME", 8.8, "8.8", ORANGE)], 40, 76, average=23.9)
    assert f"width:74.50%;background:{BLUE}" in html and f"width:22.00%;background:{ORANGE}" in html
    assert "border-left:2px dashed" in html and "* 0.5975)" in html


def test_week_bars_reading_week_is_light_and_empty_weeks_show():
    weeks = [{"week_start": date(2026, 11, 2), "bookings": 12}, {"week_start": date(2026, 11, 9), "bookings": 7},
             {"week_start": date(2026, 11, 16), "bookings": 0}]
    html = charts.week_bars(weeks, date(2026, 11, 9))
    assert f"height:84.0px;background:{BLUE}" in html
    assert f"height:49.0px;background:{LIGHT_BLUE}" in html
    assert f"height:2.0px;background:{BLUE}" in html


def test_utilisation_table_scale():
    html = charts.utilisation_table([{"name": "Study Room A", "utilisation": 31.1, "no_show_hours": 17.0}], 35)
    assert "width:88.86%" in html and "31.1%" in html and ">17<" in html
