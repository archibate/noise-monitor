"""Background collector: one A-weighted level per second, into SQLite."""

import signal
import sys
import time
from datetime import datetime, timedelta

import numpy as np
import sounddevice as sd

from . import config, store, volume
from .weighting import db_a

RETRY_DELAY = 2.0  # seconds to wait before reopening a lost device
PRUNE_EVERY = 3600  # drop expired rows once an hour
SILENT_FRACTION = 0.1  # a block this full of exact zeros is muted, not quiet


class _Stop(Exception):
    pass


def _prune_old(conn) -> None:
    if config.RETENTION_DAYS <= 0:
        return
    cutoff = datetime.now() - timedelta(days=config.RETENTION_DAYS)
    dropped = store.prune(conn, cutoff)
    if dropped:
        print(f"pruned {dropped} readings older than {cutoff:%Y-%m-%d}", flush=True)


def _install_signal_handlers() -> None:
    def handler(signum, frame):
        raise _Stop

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)


def _collect_forever(conn, gain: volume.VolumeTracker) -> None:
    """Open the mic and log one reading per second until the device dies."""
    with sd.InputStream(
        device=config.DEVICE,
        channels=1,
        samplerate=config.SAMPLE_RATE,
        dtype="float32",
        blocksize=config.SAMPLE_RATE // 8,
    ) as stream:
        print(
            f"capturing from {sd.query_devices(stream.device)['name']!r}"
            f" at {config.SAMPLE_RATE} Hz",
            flush=True,
        )
        seconds = 0
        muted = False
        previous_gain = gain.poll()
        source, offset = "", config.DB_OFFSET_UNKNOWN
        while True:
            block, overflowed = stream.read(config.SAMPLE_RATE)
            if overflowed:
                print("warning: input overflow, block may be short", file=sys.stderr)
            samples = np.asarray(block)
            if np.count_nonzero(samples == 0.0) >= SILENT_FRACTION * samples.size:
                # A muted source delivers digital silence, and the seconds on
                # either side of a mute are part silence too.  The room level
                # is unknowable then, so leave a gap rather than log a dip.
                if not muted:
                    muted = True
                    print("input is silent (muted?), pausing", file=sys.stderr, flush=True)
                continue
            if muted:
                muted = False
                print("input is live again", flush=True)
            current_gain = gain.poll()
            changed, previous_gain = current_gain != previous_gain, current_gain
            if changed:
                # The slider moved somewhere inside this block, so no single
                # gain describes it.  Drop the second instead of guessing.
                print(
                    f"capture gain moved to {current_gain:.2f} dB, skipping one second",
                    flush=True,
                )
                continue
            # An unreadable source keeps the offset we had; swapping it for a
            # default would quietly shift every reading by tens of dB.
            fresh = volume.current_source(config.PULSE_SOURCE)
            if fresh and fresh != source:
                source, offset = fresh, config.db_offset(fresh)
                print(f"microphone {source}, offset {offset:+.1f} dB", flush=True)
            level = db_a(samples, config.SAMPLE_RATE) - current_gain + offset
            store.record(conn, int(time.time()), round(level, 2))
            seconds += 1
            if seconds % PRUNE_EVERY == 0:
                _prune_old(conn)


def run() -> int:
    """Collector entry point; reconnects across suspend and PipeWire restarts."""
    _install_signal_handlers()
    conn = store.open_write()
    gain = volume.VolumeTracker(config.PULSE_SOURCE)
    print(f"capture gain compensation: {gain.poll():.2f} dB", flush=True)
    try:
        while True:
            try:
                _collect_forever(conn, gain)
            except _Stop:
                raise
            except sd.PortAudioError as exc:
                print(f"audio device lost ({exc}), retrying", file=sys.stderr)
                time.sleep(RETRY_DELAY)
    except _Stop:
        print("collector stopped", flush=True)
        return 0
    finally:
        conn.close()
