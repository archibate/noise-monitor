"""Live terminal dashboard, Tokyo Night flavoured."""

import sqlite3
from datetime import datetime, timedelta
from typing import ClassVar

from textual.app import App, ComposeResult
from textual.containers import Center, Horizontal, Vertical
from textual.widgets import Digits, Footer, Header, Static

from . import config, render, store

WINDOW_CHOICES = [1, 5, 10, 30, 60, 180]


class NoiseApp(App):
    TITLE = "noise monitor"

    CSS = f"""
    Screen {{
        background: {render.BG};
        color: {render.FG};
    }}
    Header {{
        background: {render.PANEL};
        color: {render.BLUE};
    }}
    Footer {{
        background: {render.PANEL};
        color: {render.MUTED};
    }}
    #body {{
        padding: 1 2;
    }}
    #gauge {{
        height: auto;
        padding: 1 0;
    }}
    #readout {{
        width: auto;
        height: auto;
    }}
    #level {{
        width: auto;
        color: {render.FG};
    }}
    #mood {{
        width: auto;
        padding: 2 0 0 2;
        color: {render.MUTED};
    }}
    #chart {{
        height: auto;
        padding: 1 0;
    }}
    #stats {{
        height: auto;
        color: {render.MUTED};
    }}
    """

    BINDINGS: ClassVar = [
        ("q", "quit", "退出"),
        ("plus,equals_sign", "wider", "窗口加长"),
        ("minus,underscore", "narrower", "窗口缩短"),
    ]

    def __init__(self, minutes: int = 10) -> None:
        super().__init__()
        self.minutes = minutes
        self._conn: sqlite3.Connection | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(id="body"):
            with Center(id="gauge"), Horizontal(id="readout"):
                yield Digits("--.-", id="level")
                yield Static("dB(A)", id="mood")
            yield Static(id="chart")
            yield Static(id="stats")
        yield Footer()

    def on_mount(self) -> None:
        self.tick()
        self.set_interval(1.0, self.tick)

    # data -------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection | None:
        if self._conn is None:
            try:
                self._conn = store.open_read()
            except store.NoDataError:
                return None
        return self._conn

    def tick(self) -> None:
        self.sub_title = f"最近 {self.minutes} 分钟"
        conn = self._connect()
        if conn is None:
            self._show_offline("等待采集器写入数据库…")
            return
        end = datetime.now()
        start = end - timedelta(minutes=self.minutes)
        try:
            readings = store.readings_between(conn, start, end)
        except sqlite3.Error:
            self._conn = None
            self._show_offline("数据库读取失败，重试中…")
            return
        if not readings:
            self._show_offline(f"最近 {self.minutes} 分钟没有数据，采集器可能没在跑")
            return
        self._show(readings, start, end)

    # rendering --------------------------------------------------------

    def _show_offline(self, message: str) -> None:
        self.query_one("#level", Digits).update("--.-")
        self.query_one("#mood", Static).update("dB(A)")
        self.query_one("#chart", Static).update(f"[{render.MUTED}]{message}[/]")
        self.query_one("#stats", Static).update("")

    def _show(self, readings: list[store.Reading], start: datetime, end: datetime) -> None:
        current = readings[-1]
        age = end.timestamp() - current.timestamp
        colour = render.level_colour(current.db_level)

        level = self.query_one("#level", Digits)
        level.update(f"{current.db_level:.1f}")
        level.styles.color = colour
        self.query_one("#mood", Static).update(
            f"dB(A)  [{colour}]{render.describe(current.db_level)}[/]"
        )

        chart = self.query_one("#chart", Static)
        width = chart.content_size.width or self.size.width - 4
        lines = render.chart_block(readings, start, end, max(width - render.GUTTER, 16), 9)
        chart.update("\n".join(lines))

        stats = store.summarise(readings)
        text = (
            f"  [{render.level_colour(stats.minimum)}]min {stats.minimum:5.1f}[/]"
            f"   [{render.level_colour(stats.average)}]avg {stats.average:5.1f}[/]"
            f"   [{render.level_colour(stats.maximum)}]max {stats.maximum:5.1f}[/]"
            f"   峰值 {stats.peak_at:%H:%M:%S}"
        )
        if age > config.STALE_SECONDS:
            text += f"   [{render.RAMP[-1][1]}]采集器已停 {age:.0f}s[/]"
        self.query_one("#stats", Static).update(text)

    # actions ----------------------------------------------------------

    def action_wider(self) -> None:
        larger = [m for m in WINDOW_CHOICES if m > self.minutes]
        self.minutes = larger[0] if larger else WINDOW_CHOICES[-1]
        self.tick()

    def action_narrower(self) -> None:
        smaller = [m for m in WINDOW_CHOICES if m < self.minutes]
        self.minutes = smaller[-1] if smaller else WINDOW_CHOICES[0]
        self.tick()
