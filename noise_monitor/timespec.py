"""Parse the human time ranges accepted by ``noise query``.

Understood, in any combination::

    7/30 8:00-12:00     2026-07-30 8:00-12:00     today 9-18
    7/30                yesterday                 20:00-2:00
"""

import re
from datetime import date, datetime, time, timedelta

_YMD = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")
_MD = re.compile(r"^(\d{1,2})/(\d{1,2})$")
_RANGE = re.compile(r"^(\d{1,2})(?::(\d{2}))?-(\d{1,2})(?::(\d{2}))?$")
_CLOCK = re.compile(r"^(\d{1,2}):(\d{2})$")

_DAY_WORDS = {
    "today": 0,
    "今天": 0,
    "yesterday": -1,
    "昨天": -1,
    "前天": -2,
}


class BadTimeSpec(ValueError):
    """The range string could not be understood."""


def _parse_day(token: str, today: date) -> date | None:
    if token.lower() in _DAY_WORDS:
        return today + timedelta(days=_DAY_WORDS[token.lower()])
    m = _YMD.match(token)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = _MD.match(token)
    if m:
        guess = date(today.year, int(m[1]), int(m[2]))
        # "12/31" asked for in January means last year, not eleven months off.
        return guess.replace(year=guess.year - 1) if guess > today else guess
    return None


def _parse_clock(hour: str, minute: str | None) -> time:
    h, m = int(hour), int(minute or 0)
    if h == 24 and m == 0:
        return time(23, 59, 59)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise BadTimeSpec(f"{h}:{m:02d} is not a valid time")
    return time(h, m)


def parse_range(spec: str, now: datetime | None = None) -> tuple[datetime, datetime]:
    """Return the half-open [start, end) the spec describes, in local time."""
    now = now or datetime.now()
    text = re.sub(r"\s*[-~～至]\s*", "-", spec.strip().replace("：", ":"))
    if not text:
        raise BadTimeSpec("empty time range")

    day: date | None = None
    span: tuple[time, time] | None = None
    for token in text.split():
        parsed_day = _parse_day(token, now.date())
        if parsed_day is not None:
            day = parsed_day
            continue
        m = _RANGE.match(token)
        if m:
            span = (_parse_clock(m[1], m[2]), _parse_clock(m[3], m[4]))
            continue
        m = _CLOCK.match(token)
        if m:  # a bare time means "that hour"
            start_at = _parse_clock(m[1], m[2])
            span = (start_at, time((start_at.hour + 1) % 24, start_at.minute))
            continue
        raise BadTimeSpec(f"don't understand {token!r} in {spec!r}")

    if day is None and span is None:
        raise BadTimeSpec(f"don't understand {spec!r}")
    if span is None:
        start = datetime.combine(day, time.min)
        return start, start + timedelta(days=1)

    day = day or now.date()
    start = datetime.combine(day, span[0])
    end = datetime.combine(day, span[1])
    if end <= start:  # 20:00-2:00 runs past midnight
        end += timedelta(days=1)
    return start, end
