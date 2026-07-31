"""SQLite storage for per-second sound levels.

Timestamps are unix epoch seconds; every bucket and label is built with
``datetime.fromtimestamp`` so days and hours follow local time, not UTC.
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    timestamp INTEGER PRIMARY KEY,
    db_level  REAL NOT NULL
);
"""


class NoDataError(Exception):
    """Raised when a query finds no readings to report on."""


@dataclass(frozen=True)
class Reading:
    timestamp: int
    db_level: float

    @property
    def when(self) -> datetime:
        return datetime.fromtimestamp(self.timestamp)


@dataclass(frozen=True)
class Stats:
    count: int
    minimum: float
    maximum: float
    average: float
    peak_at: datetime
    quiet_at: datetime


def open_write(path: Path | None = None) -> sqlite3.Connection:
    """Open (creating if needed) the database for the collector daemon."""
    path = path or config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def open_read(path: Path | None = None) -> sqlite3.Connection:
    """Open the database read-only, so a query never creates an empty file."""
    path = path or config.DB_PATH
    if not path.exists():
        raise NoDataError(
            f"no database at {path} — is the collector running?  "
            "start it with: systemctl --user start noise-monitor"
        )
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)


def record(conn: sqlite3.Connection, timestamp: int, db_level: float) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO readings (timestamp, db_level) VALUES (?, ?)",
        (timestamp, db_level),
    )
    conn.commit()


def prune(conn: sqlite3.Connection, before: datetime) -> int:
    """Drop readings older than `before`, returning how many went."""
    cursor = conn.execute(
        "DELETE FROM readings WHERE timestamp < ?", (int(before.timestamp()),)
    )
    conn.commit()
    return cursor.rowcount


def latest(conn: sqlite3.Connection) -> Reading | None:
    row = conn.execute(
        "SELECT timestamp, db_level FROM readings ORDER BY timestamp DESC LIMIT 1"
    ).fetchone()
    return Reading(*row) if row else None


def readings_between(conn: sqlite3.Connection, start: datetime, end: datetime) -> list[Reading]:
    rows = conn.execute(
        "SELECT timestamp, db_level FROM readings"
        " WHERE timestamp >= ? AND timestamp < ? ORDER BY timestamp",
        (int(start.timestamp()), int(end.timestamp())),
    ).fetchall()
    return [Reading(*row) for row in rows]


def summarise(readings: list[Reading]) -> Stats:
    if not readings:
        raise NoDataError("no readings in that period")
    loudest = max(readings, key=lambda r: r.db_level)
    quietest = min(readings, key=lambda r: r.db_level)
    return Stats(
        count=len(readings),
        minimum=quietest.db_level,
        maximum=loudest.db_level,
        average=sum(r.db_level for r in readings) / len(readings),
        peak_at=loudest.when,
        quiet_at=quietest.when,
    )


def hourly_average(readings: list[Reading]) -> list[tuple[datetime, float]]:
    """Average level per clock hour, ordered by time."""
    buckets: dict[datetime, list[float]] = {}
    for r in readings:
        hour = r.when.replace(minute=0, second=0, microsecond=0)
        buckets.setdefault(hour, []).append(r.db_level)
    return [(h, sum(v) / len(v)) for h, v in sorted(buckets.items())]


def top_peaks(
    readings: list[Reading], count: int = 10, apart: timedelta = timedelta(minutes=3)
) -> list[Reading]:
    """Loudest moments, keeping them at least `apart` from each other.

    Without the spacing rule a single noisy minute would fill the whole list.
    """
    picked: list[Reading] = []
    for r in sorted(readings, key=lambda r: r.db_level, reverse=True):
        if all(abs(r.timestamp - p.timestamp) >= apart.total_seconds() for p in picked):
            picked.append(r)
            if len(picked) >= count:
                break
    return sorted(picked, key=lambda r: r.timestamp)


def today_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or datetime.now()
    start = datetime.combine(now.date(), time.min)
    return start, start + timedelta(days=1)
