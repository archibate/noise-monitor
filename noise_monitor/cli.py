"""Command line interface: ``noise``, ``noise now``, ``history``, ``query``, ``peak``."""

import argparse
import sqlite3
import sys
from datetime import datetime, timedelta

from rich.console import Console

from . import config, render, store
from .store import NoDataError, Reading
from .timespec import BadTimeSpec, parse_range

CHART_HEIGHT = 7


def _console() -> Console:
    return Console(highlight=False)


def _chart_width(console: Console) -> int:
    return max(min(console.width - 8, 96), 24)


def _draw(console: Console, readings: list[Reading], start: datetime, end: datetime) -> None:
    width = _chart_width(console)
    for line in render.chart_block(readings, start, end, width, CHART_HEIGHT):
        console.print(line)


def _duration(seconds: int) -> str:
    if seconds < 120:
        return f"{seconds} 秒"
    if seconds < 7200:
        return f"{seconds / 60:.0f} 分钟"
    return f"{seconds / 3600:.1f} 小时"


def _hour_label(bucket: tuple[datetime, float]) -> str:
    hour, level = bucket
    return (
        f"{hour:%m-%d %H:00}-{(hour + timedelta(hours=1)):%H:00}"
        f" [{render.level_colour(level)}]{level:.1f} dB(A)[/]"
    )


def _print_stats(console: Console, readings: list[Reading]) -> None:
    stats = store.summarise(readings)
    console.print(
        f"  [{render.level_colour(stats.minimum)}]min {stats.minimum:5.1f}[/]"
        f"   [{render.level_colour(stats.average)}]avg {stats.average:5.1f}[/]"
        f"   [{render.level_colour(stats.maximum)}]max {stats.maximum:5.1f}[/]"
        f" [{render.MUTED}]dB(A)   共 {_duration(stats.count)}[/]"
    )
    console.print(
        f"  [{render.MUTED}]peak at[/] {stats.peak_at:%m-%d %H:%M:%S}"
        f"   [{render.MUTED}]quietest at[/] {stats.quiet_at:%m-%d %H:%M:%S}"
    )


def cmd_now(args) -> int:
    conn = store.open_read()
    reading = store.latest(conn)
    if reading is None:
        raise NoDataError("no readings recorded yet")
    age = datetime.now().timestamp() - reading.timestamp
    if args.plain:
        print(f"{reading.db_level:.1f}")
    else:
        print(f"{reading.db_level:.1f} dB(A)")
    if age > config.STALE_SECONDS:
        print(
            f"warning: reading is {age:.0f}s old, collector may be down"
            " (systemctl --user status noise-monitor)",
            file=sys.stderr,
        )
        return 1
    return 0


def cmd_history(args) -> int:
    console = _console()
    conn = store.open_read()
    end = datetime.now()
    start = end - timedelta(hours=args.hours)
    readings = store.readings_between(conn, start, end)
    if not readings:
        raise NoDataError(f"no readings in the last {args.hours} h")

    console.print(
        f"[{render.BLUE}]最近 {args.hours} 小时[/]"
        f" [{render.MUTED}]{start:%m-%d %H:%M} → {end:%m-%d %H:%M}[/]"
    )
    _print_stats(console, readings)
    console.print()
    _draw(console, readings, start, end)

    hours = store.hourly_average(readings)
    console.print()
    console.print(
        f"  [{render.MUTED}]最吵时段[/] {_hour_label(max(hours, key=lambda h: h[1]))}"
    )
    if len(hours) > 1:
        console.print(
            f"  [{render.MUTED}]最静时段[/] {_hour_label(min(hours, key=lambda h: h[1]))}"
        )
    return 0


def cmd_query(args) -> int:
    console = _console()
    start, end = parse_range(" ".join(args.range))
    conn = store.open_read()
    readings = store.readings_between(conn, start, end)
    if not readings:
        raise NoDataError(f"no readings between {start:%m-%d %H:%M} and {end:%m-%d %H:%M}")

    console.print(
        f"[{render.BLUE}]{start:%m-%d %H:%M} → {end:%m-%d %H:%M}[/]"
        f" [{render.MUTED}]({(end - start).total_seconds() / 3600:.1f} h)[/]"
    )
    _print_stats(console, readings)
    console.print()
    _draw(console, readings, start, end)
    return 0


def cmd_peak(args) -> int:
    console = _console()
    conn = store.open_read()
    start, end = store.today_bounds()
    readings = store.readings_between(conn, start, end)
    if not readings:
        raise NoDataError("no readings today yet")

    peaks = store.top_peaks(readings, count=args.count)
    console.print(
        f"[{render.BLUE}]今日峰值 top {len(peaks)}[/]"
        f" [{render.MUTED}]{start:%Y-%m-%d}，同一次噪音只取最响的一秒[/]"
    )
    ranked = sorted(peaks, key=lambda r: r.db_level, reverse=True)
    loudest = ranked[0].db_level
    for i, r in enumerate(ranked, 1):
        bar = "█" * max(int((r.db_level - loudest + 20) / 20 * 24), 1)
        colour = render.level_colour(r.db_level)
        console.print(
            f"  [{render.MUTED}]{i:2d}[/]  {r.when:%H:%M:%S}"
            f"  [{colour}]{r.db_level:5.1f}[/] [{render.MUTED}]dB(A)[/]"
            f"  [{colour}]{bar}[/] [{render.MUTED}]{render.describe(r.db_level)}[/]"
        )
    return 0


def cmd_daemon(args) -> int:
    from . import capture

    return capture.run()


def cmd_tui(args) -> int:
    from .tui import NoiseApp

    NoiseApp(minutes=args.minutes).run()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="noise",
        description="麦克风噪音监控：无参数进入实时 TUI，子命令供 SSH 远程查询",
    )
    parser.add_argument(
        "-m", "--minutes", type=int, default=10, help="TUI 波形窗口长度（默认 10 分钟）"
    )
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("now", help="打印当前分贝，一行输出")
    p.add_argument("--plain", action="store_true", help="只打印数字，不带单位")
    p.set_defaults(func=cmd_now)

    p = sub.add_parser("history", help="最近 24 小时统计")
    p.add_argument("-H", "--hours", type=float, default=24, help="回看小时数")
    p.set_defaults(func=cmd_history)

    p = sub.add_parser("query", help='查询时段，如 "7/30 8:00-12:00"')
    p.add_argument("range", nargs="+", help='时段描述，如 "7/30 8:00-12:00"')
    p.set_defaults(func=cmd_query)

    p = sub.add_parser("peak", help="今日峰值 top 10")
    p.add_argument("-n", "--count", type=int, default=10, help="列出几条")
    p.set_defaults(func=cmd_peak)

    p = sub.add_parser("daemon", help="前台运行采集器（systemd 用）")
    p.set_defaults(func=cmd_daemon)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handler = getattr(args, "func", cmd_tui)
    try:
        return handler(args)
    except (NoDataError, BadTimeSpec) as exc:
        print(f"noise: {exc}", file=sys.stderr)
        return 1
    except sqlite3.Error as exc:
        # A read-only connection cannot recover a write-ahead log, so an
        # unclean daemon kill can leave the file briefly unreadable.
        print(f"noise: database unreadable ({exc})", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
