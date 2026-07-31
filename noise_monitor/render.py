"""ASCII charts and the Tokyo Night colour ramp shared by the CLI and TUI."""

import math
from datetime import datetime

from .store import Reading

BLOCKS = "▁▂▃▄▅▆▇█"

# Tokyo Night
BG = "#1a1b26"
PANEL = "#16161e"
FG = "#c0caf5"
MUTED = "#565f89"
BLUE = "#7aa2f7"
CYAN = "#7dcfff"

# Quiet to loud.
RAMP = [
    (35.0, "#7dcfff"),  # cyan
    (45.0, "#9ece6a"),  # green
    (55.0, "#e0af68"),  # yellow
    (65.0, "#ff9e64"),  # orange
    (999.0, "#f7768e"),  # red
]


def level_colour(db: float) -> str:
    for limit, colour in RAMP:
        if db < limit:
            return colour
    return RAMP[-1][1]


def describe(db: float) -> str:
    if db < 35:
        return "安静"
    if db < 45:
        return "轻微"
    if db < 55:
        return "正常"
    if db < 65:
        return "偏吵"
    return "很吵"


def buckets(
    readings: list[Reading], width: int, start: datetime, end: datetime
) -> list[float | None]:
    """Loudest reading in each of `width` columns spanning [start, end).

    A bar shows the peak of its column, not the mean: averaging hides exactly
    the short bangs a noise log is kept for, and it also makes the chart scale
    agree with the min/max printed above it.

    Columns are placed against the requested window, not against the data, so
    a stretch with no readings stays None and shows up as a hole rather than
    silently stretching the rest of the chart across it.
    """
    if width <= 0:
        return []
    origin = start.timestamp()
    span = max(end.timestamp() - origin, 1.0)
    peaks: list[float | None] = [None] * width
    for r in readings:
        i = int((r.timestamp - origin) / span * width)
        if 0 <= i < width and (peaks[i] is None or r.db_level > peaks[i]):
            peaks[i] = r.db_level
    return peaks


def sparkline(values: list[float | None], low: float, high: float) -> str:
    span = max(high - low, 1e-6)
    out = []
    for v in values:
        if v is None:
            out.append(" ")
        else:
            level = (v - low) / span
            index = min(int(level * len(BLOCKS)), len(BLOCKS) - 1)
            out.append(BLOCKS[max(index, 0)])
    return "".join(out)


def chart(values: list[float | None], low: float, high: float, height: int) -> list[str]:
    """Multi-row bar chart, one rich-markup string per row, top row first."""
    span = max(high - low, 1e-6)
    rows: list[str] = []
    for row in range(height, 0, -1):
        cells = []
        for v in values:
            if v is None:
                cells.append(" ")
                continue
            filled = (v - low) / span * height
            colour = level_colour(v)
            if filled >= row:
                cells.append(f"[{colour}]█[/]")
            elif filled > row - 1:
                part = BLOCKS[min(int((filled - row + 1) * len(BLOCKS)), len(BLOCKS) - 1)]
                cells.append(f"[{colour}]{part}[/]")
            else:
                cells.append(" ")
        rows.append("".join(cells))
    return rows


GUTTER = 5  # width of the "999 ┤" y-axis column


def chart_block(
    readings: list[Reading],
    start: datetime,
    end: datetime,
    width: int,
    height: int,
) -> list[str]:
    """Full chart as rich-markup lines: bars, y-axis, baseline, time labels."""
    values = buckets(readings, width, start, end)
    seen = [v for v in values if v is not None]
    if not seen:
        return []
    low = math.floor(min(seen)) - 1
    high = math.ceil(max(seen)) + 1
    rows = chart(values, low, high, height)
    lines = []
    for i, row in enumerate(rows):
        if i == 0:
            gutter = f"{high:3.0f} ┤"
        elif i == len(rows) - 1:
            gutter = f"{low:3.0f} ┤"
        else:
            gutter = "    │"
        lines.append(f"[{MUTED}]{gutter}[/]{row}")
    lines.append(f"[{MUTED}]    └{'─' * width}[/]")
    lines.append(f"[{MUTED}]     {time_axis(start, end, width)}[/]")
    return lines


def time_axis(start: datetime, end: datetime, width: int, ticks: int = 5) -> str:
    """A row of time labels spread under a chart of `width` columns."""
    span = (end - start).total_seconds()
    line = [" "] * width
    ticks = max(2, min(ticks, width // 7))  # "HH:MM" plus a two-space gap
    for i in range(ticks):
        pos = int(i * (width - 1) / max(ticks - 1, 1))
        moment = start.timestamp() + span * pos / max(width - 1, 1)
        label = datetime.fromtimestamp(moment).strftime("%H:%M")
        pos = min(max(pos - len(label) // 2, 0), width - len(label))
        line[pos : pos + len(label)] = label
    return "".join(line)
