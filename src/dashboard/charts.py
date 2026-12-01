"""Drawing code for the dashboard: CSS plus the HTML for each panel and chart.

Nothing in here touches the database. Each function gets plain data that
analytics.py has already worked out and hands back an HTML string, which the
pages then show with st.html. Sizes and colours come from the "Visual system"
part of the spec (most of the colours live in constants.py).
"""
from base64 import b64encode
from html import escape

from src.dashboard import format as fmt
from src.dashboard.constants import (
    ACCENT, BLUE, CLOSING_HOUR, HEAT_RAMP, LIGHT_BLUE, MUTED, OPEN_HOURS_PER_DAY, OPENING_HOUR, ORANGE,
    STATUS_LABELS, STATUS_STYLE,
)

# CSS used on every page. Streamlit's own widgets get their colours from
# .streamlit/config.toml; this mostly fixes spacing and styles our own HTML.
GLOBAL_CSS = """
<style>
/* Sidebar: 280px wide, 32px top/bottom and 24px side padding */
section[data-testid="stSidebar"] { width: 280px !important; min-width: 280px !important; }
[data-testid="stSidebarUserContent"] { padding: 32px 24px !important; }
[data-testid="stSidebarHeader"] { display: none; }
[data-testid="stSidebar"] hr { margin: 8px 0; border-color: #d5d8de; }
/* Main area: 40px top, 48px sides, 64px bottom */
[data-testid="stMainBlockContainer"] { padding: 40px 48px 64px !important; max-width: none !important; }
[data-testid="stMain"] h1 { font-size: 34px; font-weight: 700; padding: 0 0 4px; }
[data-testid="stCaptionContainer"] { font-size: 15px; color: #5c5f6b; }
@media (max-width: 640px) { [data-testid="stMainBlockContainer"] { padding: 24px 16px 48px !important; } }

/* Sidebar blocks */
.clr-app { font-size: 22px; font-weight: 700; color: #31333f; line-height: 1.2; }
.clr-sub { font-size: 14px; color: #5c5f6b; margin-top: 4px; }
.clr-user { background: #fff; border-radius: 8px; padding: 12px; display: flex; gap: 12px; align-items: center; }
.clr-avatar { width: 36px; height: 36px; border-radius: 50%; background: #31333f; color: #fff; flex: none;
  display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 600; }
.clr-user-name { font-size: 15px; font-weight: 600; color: #31333f; }
.clr-user-role { font-size: 13px; color: #5c5f6b; }
.clr-period { font-size: 16px; font-weight: 700; color: #31333f; }
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] { padding: 10px 12px; border-radius: 6px; margin: 0; }
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p { font-size: 15px; color: #31333f; }
.clr-nav-current [data-testid="stPageLink-NavLink"] { background: #fff !important; }
.clr-nav-current [data-testid="stPageLink-NavLink"] p { font-weight: 600; }
/* Date fields as in the design: just the date, no calendar icon */
[data-testid="stSidebar"] [data-testid="stDateInputCalendarButton"] { display: none; }
[data-testid="stSidebar"] [data-testid="stDateInputFieldsScroller"] > div > div > div { padding: 8px 8px; }
.st-key-download button { background: #fff; border: 1px solid #d5d8de; }
.st-key-logout button { color: #5c5f6b; justify-content: flex-start; padding-left: 12px; }

/* Panels and figure cards */
.clr-grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
@media (max-width: 900px) { .clr-grid2 { grid-template-columns: 1fr; } }
.clr-panel { border: 1px solid #e6e9ef; border-radius: 8px; padding: 20px; display: flex; flex-direction: column;
  gap: 12px; color: #31333f; min-width: 0; }
.clr-panel-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.clr-panel-title { font-size: 19px; font-weight: 600; }
.clr-note { font-size: 13px; color: #5c5f6b; }
.clr-cards { display: grid; gap: 16px; }
.clr-card { border: 1px solid #e6e9ef; border-radius: 8px; color: #31333f; }
.clr-card-label { font-size: 14px; color: #5c5f6b; }
.clr-card-value { font-weight: 600; line-height: 1.25; margin: 2px 0; font-variant-numeric: tabular-nums; }
.clr-num { font-variant-numeric: tabular-nums; text-align: right; font-size: 14px; }

/* Horizontal bar lists */
.clr-bars { display: flex; flex-direction: column; gap: 8px; position: relative; font-size: 14px; }
.clr-bar-row { display: grid; gap: 12px; align-items: center; }
.clr-bar-label { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.clr-track { height: 16px; background: #f0f2f6; border-radius: 3px; position: relative; }
.clr-fill { height: 16px; border-radius: 3px; }

/* Utilisation table */
.clr-table { width: 100%; border-collapse: collapse; font-size: 14px; }
.clr-table th { color: #5c5f6b; font-weight: 600; text-align: left; padding: 8px; border-bottom: 1px solid #e6e9ef; }
.clr-table td { padding: 8px; border-bottom: 1px solid #f0f2f6; }
.clr-table th:last-child, .clr-table td:last-child { text-align: right; }
.clr-prog { display: flex; align-items: center; gap: 8px; }
.clr-prog-track { flex: 1; height: 8px; background: #f0f2f6; border-radius: 4px; max-width: 120px; }
.clr-prog-fill { height: 8px; background: #257de0; border-radius: 4px; }

/* Heatmap */
.clr-heat-wrap { overflow-x: auto; }
.clr-heat { display: grid; grid-template-columns: 44px repeat(13, 1fr); gap: 2px; min-width: 560px; font-size: 12px; }
.clr-heat-h { color: #5c5f6b; text-align: center; padding-bottom: 4px; }
.clr-heat-d { color: #5c5f6b; display: flex; align-items: center; }
.clr-heat-c { height: 30px; border-radius: 3px; display: flex; align-items: center; justify-content: center;
  font-variant-numeric: tabular-nums; }

/* Weekly line chart */
.clr-line { display: grid; grid-template-columns: 32px 1fr; gap: 6px; }
.clr-line-y { position: relative; height: 180px; font-size: 11px; color: #5c5f6b; }
.clr-line-y span { position: absolute; right: 0; transform: translateY(50%); }
.clr-line-plot { position: relative; height: 180px; }
.clr-line-x { position: relative; height: 18px; font-size: 11px; color: #5c5f6b; grid-column: 2; }
.clr-line-x span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
.clr-legend { display: flex; gap: 16px; font-size: 13px; color: #5c5f6b; align-items: center; }
.clr-swatch { display: inline-block; width: 14px; height: 3px; vertical-align: middle; margin-right: 6px; }

/* Resources page: weekly bars */
.clr-wbars { display: flex; gap: 6px; align-items: flex-end; height: 120px; }
.clr-wbar { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; }
.clr-wbar-n { font-size: 12px; margin-bottom: 4px; font-variant-numeric: tabular-nums; }
.clr-wbar-b { width: 100%; max-width: 48px; border-radius: 3px 3px 0 0; }
.clr-wlabels { display: flex; gap: 6px; font-size: 12px; color: #5c5f6b; }
.clr-wlabels span { flex: 1; text-align: center; }

/* Resources page: resource and day buttons */
.st-key-res_grid { display: grid !important; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 8px; }
.st-key-res_grid > div { width: auto !important; min-width: 0 !important; height: 100%; }
.st-key-res_grid > div > div, .st-key-res_grid [data-testid="stButton"] { height: 100%; }
.st-key-res_grid button { min-height: 56px; width: 100%; padding: 10px 12px; border-radius: 8px;
  border: 1px solid #d5d8de; justify-content: flex-start; text-align: left; height: 100%; }
.st-key-res_grid button > div { justify-content: flex-start !important; width: 100%; }
.st-key-res_grid button * { white-space: normal !important; overflow: visible !important; text-overflow: clip !important; }
.st-key-res_grid button [data-testid="stMarkdownContainer"] p { margin: 0; text-align: left; }
.st-key-res_grid button [data-testid="stMarkdownContainer"] p strong { font-size: 15px; font-weight: 600; display: block; }
.st-key-res_grid button [data-testid="stMarkdownContainer"] p { font-size: 12px; }
.st-key-res_grid button[kind="secondary"] [data-testid="stMarkdownContainer"] p { opacity: 1; }
.clr-res-name { font-size: 26px; font-weight: 700; color: #31333f; margin-top: 12px; }
.clr-res-sub { font-size: 15px; color: #5c5f6b; }
.st-key-day_row { justify-content: flex-end; gap: 8px; }
.st-key-day_row button { min-height: 40px; padding: 8px 12px; border-radius: 6px; }
.st-key-timeline_panel { border: 1px solid #e6e9ef !important; border-radius: 8px !important; padding: 20px !important; gap: 12px; }
[data-testid="stForm"] { max-width: 420px; }
.clr-empty { background: #e8f2fc; color: #004280; padding: 12px; border-radius: 6px; font-size: 14px; }
</style>
"""


# Builds one headline figure card (label on top, big number, small note underneath).
def _card(label, value, note, value_px, pad_px):
    # Everything goes through escape() so odd characters can't break the markup
    return (
        f'<div class="clr-card" style="padding:{pad_px}px">'
        f'<div class="clr-card-label">{escape(label)}</div>'
        f'<div class="clr-card-value" style="font-size:{value_px}px">{escape(value)}</div>'
        f'<div class="clr-note">{escape(note)}</div></div>'
    )


# Lays out a row of figure cards. Each card is a (label, value, note) tuple.
# The grid uses auto-fit so the cards wrap onto a new line on narrow screens.
def figure_cards(cards, min_px=170, value_px=32, pad_px=16):
    inner = "".join(_card(*c, value_px, pad_px) for c in cards)
    return f'<div class="clr-cards" style="grid-template-columns:repeat(auto-fit,minmax({min_px}px,1fr))">{inner}</div>'


# Wraps some content in a bordered panel with a title. `right` is an optional
# bit of HTML for the right side of the header (a legend or caption) and `note`
# is a small line of text under the body.
def panel(title, body, right="", note=""):
    note_html = f'<div class="clr-note">{escape(note)}</div>' if note else ""
    return (
        f'<div class="clr-panel"><div class="clr-panel-head"><div class="clr-panel-title">{escape(title)}</div>'
        f"{right}</div>{body}{note_html}</div>"
    )


# Puts two panels next to each other. The CSS stacks them below ~900px wide.
def two_columns(left, right):
    return f'<div class="clr-grid2">{left}{right}</div>'


# Small grey caption that sits on the right of a panel title.
def header_note(text):
    return f'<div class="clr-note">{escape(text)}</div>'


# Horizontal bar chart used for "Most booked" and the course fairness panel.
# rows = (label, value, text to show, colour). scale is the value of a full bar.
# If an average is given, a dashed line is drawn through every row at that value.
def bar_list(rows, scale, label_px, average=None):
    cols = f"grid-template-columns:{label_px}px 1fr 36px"   # label | bar | number
    out = []
    for label, value, shown, colour in rows:
        # Bar length as a percentage of the track
        width = value / scale * 100 if scale else 0
        out.append(
            f'<div class="clr-bar-row" style="{cols}">'
            f'<div class="clr-bar-label" title="{escape(label)}">{escape(label)}</div>'
            f'<div class="clr-track"><div class="clr-fill" style="width:{width:.2f}%;background:{colour}"></div></div>'
            f'<div class="clr-num">{escape(shown)}</div></div>'
        )
    line = ""
    if average is not None and scale:
        # The bar column starts after the label and a 12px gap, and loses the
        # number column plus both gaps (24px) from its width. calc() lets the
        # browser work out the exact position at whatever width the panel is.
        left = f"calc({label_px}px + 12px + (100% - {label_px}px - 36px - 24px) * {average / scale:.4f})"
        line = f'<div style="position:absolute;top:-4px;bottom:-4px;left:{left};border-left:2px dashed {MUTED}"></div>'
    return f'<div class="clr-bars">{"".join(out)}{line}</div>'


# The "Weekly bookings" line chart on the Overview page: bookings and
# cancellations per week, with a light band behind the reading week.
def weekly_line(weeks, reading_week):
    n = len(weeks)
    # The highest point on either line decides the y axis
    peak = max([w["bookings"] for w in weeks] + [w["cancelled"] for w in weeks] + [0])
    steps = fmt.axis_steps(peak)
    top = max(peak * 1.08, steps[-1])   # leave 8% of space above the highest value

    # The drawing uses a 0-100 coordinate box in both directions, which gets
    # stretched to the panel size. These turn a week number / value into coords.
    def x(i):
        return 50 if n == 1 else i / (n - 1) * 100   # a single week sits in the middle

    def y(v):
        return 100 - v / top * 100                   # SVG y counts down from the top

    def points(key):
        return " ".join(f"{x(i):.3f},{y(w[key]):.3f}" for i, w in enumerate(weeks))

    # Light horizontal gridlines at each axis step
    grid = "".join(
        f'<line x1="0" x2="100" y1="{y(s):.3f}" y2="{y(s):.3f}" stroke="#e6e9ef" vector-effect="non-scaling-stroke"/>'
        for s in steps
    )

    # Reading week band: one week wide and centred on that week's point.
    # It's only drawn when the reading week is inside the chosen range.
    band, band_label = "", ""
    index = next((i for i, w in enumerate(weeks) if w["week_start"] == reading_week), None)
    if index is not None:
        width = 100 if n == 1 else 100 / (n - 1)
        band = f'<rect x="{x(index) - width / 2:.3f}" y="0" width="{width:.3f}" height="100" fill="{BLUE}" fill-opacity="0.06"/>'
        band_label = f'<span style="left:{x(index):.3f}%">Reading week</span>'

    # The two lines. non-scaling-stroke keeps them 2px thick after stretching.
    lines = "".join(
        f'<polyline points="{points(key)}" fill="none" stroke="{colour}" stroke-width="2" '
        f'vector-effect="non-scaling-stroke" stroke-linejoin="round"/>'
        for key, colour in (("bookings", BLUE), ("cancelled", ORANGE))
    )

    # st.html strips out inline <svg> tags, so the drawing is turned into an
    # image (base64 data URL) instead, which it does allow
    svg_doc = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" preserveAspectRatio="none">'
               f'{band}{grid}{lines}</svg>')
    svg = (f'<img alt="" src="data:image/svg+xml;base64,{b64encode(svg_doc.encode()).decode()}" '
           f'style="width:100%;height:180px;display:block">')

    # Axis labels are normal HTML so the text doesn't get stretched with the image
    y_labels = "".join(f'<span style="bottom:{100 - y(s):.3f}%">{s}</span>' for s in steps)
    picks = sorted({i for i in (0, 3, 7, n - 1) if 0 <= i < n})   # 1st, 4th, 8th and last week
    x_labels = "".join(f'<span style="left:{x(i):.3f}%">{fmt.short_date(weeks[i]["week_start"])}</span>' for i in picks)
    return (
        f'<div class="clr-line"><div class="clr-line-y">{y_labels}</div><div class="clr-line-plot">{svg}</div>'
        f'<div class="clr-line-x">{x_labels}</div><div class="clr-line-x" style="height:14px">{band_label}</div></div>'
    )


# Legend for the weekly chart (goes in the panel header, top right).
def line_legend():
    return (
        '<div class="clr-legend">'
        f'<span><span class="clr-swatch" style="background:{BLUE}"></span>Bookings</span>'
        f'<span><span class="clr-swatch" style="background:{ORANGE}"></span>Cancelled</span></div>'
    )


# The "Peak booking times" heatmap: one row per weekday, one column per start
# hour, each cell coloured by how busy it is and showing its count.
def heatmap(grid, peak_value, day_names):
    # First row: an empty corner, then the hour labels 08 to 20
    cells = ['<div></div>'] + [f'<div class="clr-heat-h">{h:02d}</div>' for h in range(OPENING_HOUR, CLOSING_HOUR)]
    for day, row in zip(day_names, grid):
        cells.append(f'<div class="clr-heat-d">{day}</div>')
        for value in row:
            # Pick the colour step, and use white text on the darker blues
            step = fmt.heat_step(value, peak_value)
            text = "#ffffff" if step >= 4 else "#31333f"
            # Zero cells are left blank rather than showing "0"
            cells.append(f'<div class="clr-heat-c" style="background:{HEAT_RAMP[step]};color:{text}">{value or ""}</div>')
    return f'<div class="clr-heat-wrap"><div class="clr-heat">{"".join(cells)}</div></div>'


# The "Utilisation of opening hours" table. Each row has a small progress bar
# (full width = scale) plus the percentage, and the no-show hours.
def utilisation_table(rows, scale):
    body = "".join(
        f'<tr><td>{escape(r["name"])}</td><td><div class="clr-prog"><div class="clr-prog-track">'
        f'<div class="clr-prog-fill" style="width:{r["utilisation"] / scale * 100:.2f}%"></div></div>'
        f'<span class="clr-num" style="width:44px">{fmt.pct(r["utilisation"])}</span></div></td>'
        f'<td class="clr-num">{round(r["no_show_hours"])}</td></tr>'   # whole hours, as in the design
        for r in rows
    )
    return (f'<table class="clr-table"><thead><tr><th>Resource</th><th>Used</th><th>No-show h</th></tr></thead>'
            f"<tbody>{body}</tbody></table>")


# Column chart for "Bookings per week" on the Resources page.
# The tallest week is 84px high; the reading week is drawn in a lighter blue.
def week_bars(weeks, reading_week):
    peak = max([w["bookings"] for w in weeks] + [0])
    bars, labels = [], []
    for w in weeks:
        # Scale to the busiest week, but keep at least 2px so empty weeks still show
        height = max(2, 84 * w["bookings"] / peak) if peak else 2
        colour = LIGHT_BLUE if w["week_start"] == reading_week else BLUE
        bars.append(f'<div class="clr-wbar"><div class="clr-wbar-n">{w["bookings"]}</div>'
                    f'<div class="clr-wbar-b" style="height:{height:.1f}px;background:{colour}"></div></div>')
        labels.append(f'<span>{fmt.short_date(w["week_start"])}</span>')
    return f'<div class="clr-wbars">{"".join(bars)}</div><div class="clr-wlabels">{"".join(labels)}</div>'


# Builds the day timeline as a small standalone HTML page. It has to be its own
# page (shown with components.html) because the hover/click pop-up needs JavaScript,
# which st.html won't run. now_minute is minutes after 08:00 for the red "now" line.
def timeline(bookings, now_minute=None, now_text=""):
    span = OPEN_HOURS_PER_DAY * 60   # the strip covers 08:00 to 21:00, in minutes

    # How many minutes after opening a time is
    def minutes(t):
        return (t.hour - OPENING_HOUR) * 60 + t.minute

    # Hour labels 08..21 sitting on each hour boundary, plus a faint line per hour
    hours = "".join(
        f'<span style="left:{(h - OPENING_HOUR) / OPEN_HOURS_PER_DAY * 100:.4f}%">{h:02d}</span>'
        for h in range(OPENING_HOUR, CLOSING_HOUR + 1)
    )
    ticks = "".join(
        f'<i style="left:{h / OPEN_HOURS_PER_DAY * 100:.4f}%"></i>' for h in range(1, OPEN_HOURS_PER_DAY)
    )

    bars = []
    for b in bookings:
        # Where the bar starts and how long it is, both as a share of the day
        start, length = minutes(b["start_at"]), minutes(b["end_at"]) - minutes(b["start_at"])
        fill, border, _ = STATUS_STYLE[b["status"]]
        # Everything the pop-up shows is stored on the bar as data-* attributes.
        # "late" marks bars starting after 65% of the day so the pop-up lines up
        # with their right edge instead and stays inside the panel.
        data = {
            "name": b["full_name"], "group": b["group_label"],
            "time": f'{b["start_at"]:%H:%M} to {b["end_at"]:%H:%M}', "people": fmt.people(b["attendees"]),
            "status": b["status"], "reason": b["reason"] or "", "late": "1" if start / span > 0.65 else "",
        }
        # escape() also handles quotes, so a name or reason can't break out of the attribute
        attrs = " ".join(f'data-{k}="{escape(str(v))}"' for k, v in data.items())
        bars.append(f'<div class="bar" {attrs} style="left:{start / span * 100:.4f}%;width:{length / span * 100:.4f}%;'
                    f'background:{fill};border-color:{border}"></div>')

    # The "now" line only appears when the selected day is today and we're within opening hours
    now_line = ""
    if now_minute is not None and 0 <= now_minute <= span:
        now_line = f'<div class="now" style="left:{now_minute / span * 100:.4f}%"></div>'

    # Legend: one swatch per status, then the now line if it's showing
    legend = "".join(
        f'<span><b style="background:{STATUS_STYLE[s][0]};border-color:{STATUS_STYLE[s][1]}"></b>{STATUS_LABELS[s]}</span>'
        for s in ("completed", "confirmed", "pending", "no_show")
    )
    if now_text:
        legend += f'<span><b class="nowkey"></b>Now ({escape(now_text)})</span>'

    # Status colours handed to the JavaScript for the pill in the pop-up
    pill_js = "{" + ",".join(
        f'"{s}":["{f}","{b}","{t}","{STATUS_LABELS[s]}"]' for s, (f, b, t) in STATUS_STYLE.items()
    ) + "}"

    # Drop everything into the page template
    page = TIMELINE_PAGE
    for key, value in (("%HOURS%", hours), ("%TICKS%", ticks), ("%BARS%", "".join(bars)), ("%NOW%", now_line),
                       ("%LEGEND%", legend), ("%PILLS%", pill_js), ("%ACCENT%", ACCENT)):
        page = page.replace(key, value)
    return page


# The page used for the day timeline. The %NAME% bits get swapped in by timeline().
TIMELINE_PAGE = r"""<!doctype html><html><head><style>
body { margin: 0; font-family: "Source Sans 3", "Source Sans Pro", -apple-system, "Segoe UI", sans-serif;
  color: #31333f; font-size: 14px; }
.wrap { position: relative; padding: 0 12px; }
.hours { position: relative; height: 18px; font-size: 12px; color: #5c5f6b; }
.hours span { position: absolute; transform: translateX(-50%); }
.strip { position: relative; height: 44px; background: #f7f8fa; border-radius: 6px; margin-top: 4px; }
.strip i { position: absolute; top: 0; bottom: 0; border-left: 1px solid #e6e9ef; }
.bar { position: absolute; top: 6px; bottom: 6px; border: 1px solid; border-radius: 5px; box-sizing: border-box;
  cursor: pointer; }
.bar.open { border: 2px solid #31333f; }
.now { position: absolute; top: -4px; bottom: -4px; border-left: 2px solid %ACCENT%; }
.legend { display: flex; flex-wrap: wrap; gap: 16px; font-size: 13px; color: #5c5f6b; margin-top: 14px; }
.legend b { display: inline-block; width: 14px; height: 14px; border: 1px solid; border-radius: 3px;
  box-sizing: border-box; vertical-align: -2px; margin-right: 6px; }
.legend b.nowkey { width: 2px; border: 0; background: %ACCENT%; border-radius: 0; height: 14px; }
.foot { font-size: 13px; color: #5c5f6b; margin-top: 12px; }
</style></head><body><div class="wrap">
<div class="hours">%HOURS%</div>
<div class="strip" id="strip">%TICKS%%BARS%%NOW%</div>
<div class="legend">%LEGEND%</div>
<div class="foot">Names are shown to staff and admins only, in line with the role rules. Students see only their own bookings.</div>
</div><script>
// The pop-up is drawn on the main page (this frame is too short to hold it),
// so it can overlap the panel edge and uses the app's own font.
const PILLS = %PILLS%;   // status: fill, border, text, label
const host = window.parent.document;
const POP_CSS = `
#clr-pop { position: fixed; width: 280px; box-sizing: border-box; background: #fff; border: 1px solid #d5d8de;
  border-radius: 8px; padding: 14px 16px; box-shadow: 0 6px 20px rgba(49,51,63,0.16); z-index: 1000;
  color: #31333f; font-size: 14px; display: none; }
#clr-pop .name { font-size: 16px; font-weight: 600; padding-right: 36px; }
#clr-pop .grp { color: #5c5f6b; margin-bottom: 10px; }
#clr-pop dl { display: grid; grid-template-columns: 64px 1fr; gap: 6px 0; margin: 0; }
#clr-pop dt { color: #5c5f6b; } #clr-pop dd { margin: 0; }
#clr-pop .pill { display: inline-block; font-size: 13px; border-radius: 10px; padding: 0 8px; border: 1px solid; }
#clr-pop .close { position: absolute; top: 10px; right: 10px; width: 32px; height: 32px; border: 0; border-radius: 6px;
  background: #f0f2f6; cursor: pointer; display: none; padding: 0; }
#clr-pop .close::before, #clr-pop .close::after { content: ""; position: absolute; left: 9px; right: 9px; top: 15.5px;
  border-top: 1px solid #31333f; }
#clr-pop .close::before { transform: rotate(45deg); } #clr-pop .close::after { transform: rotate(-45deg); }`;

// One shared style block and one pop-up element on the main page
if (!host.getElementById("clr-pop-css")) {
  const st = host.createElement("style"); st.id = "clr-pop-css"; st.textContent = POP_CSS; host.head.appendChild(st);
}
const old = host.getElementById("clr-pop");
if (old) old.remove();                       // a new resource or day closes any open pop-up
const pop = host.createElement("div");
pop.id = "clr-pop";
pop.innerHTML = '<button class="close" aria-label="Close"></button><div class="name"></div><div class="grp"></div>' +
  '<dl><dt>Time</dt><dd class="time"></dd><dt>People</dt><dd class="people"></dd>' +
  '<dt>Status</dt><dd><span class="pill"></span></dd><dt class="rl">Reason</dt><dd class="reason"></dd></dl>';
host.body.appendChild(pop);
const q = sel => pop.querySelector(sel);
const strip = document.getElementById("strip");
let open = null, pinned = false;

// Put the pop-up 8px under the strip, lined up with the bar's left edge (or its
// right edge for late bars). If that would run off the screen, flip it above the
// strip instead, and keep it at least 8px inside the window on every side.
function place() {
  if (!open) return;
  const gap = 8;
  const view = { w: window.parent.innerWidth, h: window.parent.innerHeight };
  const frame = window.frameElement.getBoundingClientRect();
  const b = open.getBoundingClientRect(), s = strip.getBoundingClientRect();
  const w = pop.offsetWidth, h = pop.offsetHeight;

  // Vertical: below the strip if it fits, otherwise above it if that fits better
  const below = frame.top + s.bottom + gap;
  const above = frame.top + s.top - gap - h;
  let top = below;
  if (below + h > view.h - gap && above >= gap) top = above;
  top = Math.max(gap, Math.min(top, view.h - h - gap));   // last resort: squeeze it into view

  // Horizontal: follow the bar, but never past either edge of the window
  let left = frame.left + (open.dataset.late ? b.right - w : b.left);
  left = Math.max(gap, Math.min(left, view.w - w - gap));

  pop.style.top = top + "px";
  pop.style.left = left + "px";
}

// Fill the pop-up from a bar's data and show it
function show(bar, pin) {
  if (open) open.classList.remove("open");
  open = bar; pinned = pin;
  bar.classList.add("open");
  const d = bar.dataset, p = PILLS[d.status];
  q(".name").textContent = d.name;
  q(".grp").textContent = d.group;
  q(".time").textContent = d.time;
  q(".people").textContent = d.people;
  const pill = q(".pill");
  pill.textContent = p[3]; pill.style.background = p[0]; pill.style.borderColor = p[1]; pill.style.color = p[2];
  // The reason row only appears when there is one
  q(".rl").style.display = q(".reason").style.display = d.reason ? "" : "none";
  q(".reason").textContent = d.reason;
  q(".close").style.display = pin ? "block" : "none";
  pop.style.display = "block";
  place();
}

// Close the pop-up
function hide() {
  if (open) open.classList.remove("open");
  open = null; pinned = false; pop.style.display = "none";
}

document.querySelectorAll(".bar").forEach(bar => {
  bar.addEventListener("mouseenter", () => { if (!pinned) show(bar, false); });
  bar.addEventListener("mouseleave", () => { if (!pinned) hide(); });
  // Click pins the pop-up open; clicking the same bar again closes it
  bar.addEventListener("click", () => { if (pinned && open === bar) hide(); else show(bar, true); });
});
q(".close").addEventListener("click", hide);
// Keep it next to its bar while the page scrolls or resizes; remove it with this frame
host.addEventListener("scroll", place, true);
window.parent.addEventListener("resize", place);
// When this frame is replaced (new resource or day) tidy up after ourselves,
// otherwise every click would leave another pair of listeners on the main page
window.addEventListener("pagehide", () => {
  pop.remove();
  host.removeEventListener("scroll", place, true);
  window.parent.removeEventListener("resize", place);
});

// Use the app's Source Sans font here too: copy its @font-face rules with absolute URLs
try {
  const rules = [];
  for (const sheet of host.styleSheets) {
    let list; try { list = sheet.cssRules; } catch (e) { continue; }
    for (const r of list) if (r instanceof window.parent.CSSFontFaceRule) {
      rules.push(r.cssText.replace(/url\(["']?([^"')]+)["']?\)/g,
        (m, u) => `url("${new URL(u, sheet.href || window.parent.location.href).href}")`));
    }
  }
  const st = document.createElement("style"); st.textContent = rules.join("\n"); document.head.appendChild(st);
} catch (e) {}
</script></body></html>"""
