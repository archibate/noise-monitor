"""Track the capture gain PipeWire applies to the microphone.

A reading should describe the room, not the position of the volume slider, so
the collector subtracts this gain back out before storing a level.  Measured
on this machine: moving the slider 35% → 70% raises the samples by exactly the
18.07 dB that PipeWire reports, one for one.
"""

import json
import math
import os
import subprocess
import sys

FULL_SCALE = 65536  # PulseAudio's unity volume
PACTL_TIMEOUT = 2.0


def _gain_of(raw: int) -> float:
    """dB of gain for a raw PulseAudio volume.

    PulseAudio maps the slider to amplitude cubically, so the gain is
    20·log10((raw/65536)³) — 35% (raw 22937) gives the -27.36 dB it reports.
    """
    return 60.0 * math.log10(raw / FULL_SCALE)


def current_source(source: str = "@DEFAULT_SOURCE@") -> str:
    """Name of the microphone behind `source`, '' if pactl fails.

    Only the default needs asking, and it needs asking every second: the capture
    stream follows it, so plugging a mic in swaps the microphone under us
    without any other signal.
    """
    if source != "@DEFAULT_SOURCE@":
        return source
    try:
        return subprocess.run(
            ["pactl", "get-default-source"],
            capture_output=True,
            text=True,
            timeout=PACTL_TIMEOUT,
            check=True,
            env={**os.environ, "LC_ALL": "C"},
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


class VolumeTracker:
    """Reads the source gain in dB, one `pactl` call (~7 ms) per poll."""

    def __init__(self, source: str = "@DEFAULT_SOURCE@") -> None:
        self.source = source
        self._gain_db = 0.0
        self._complained = False

    def poll(self) -> float:
        """Current capture gain; keeps the last known value if pactl fails."""
        fresh = self._read()
        if fresh is not None:
            self._gain_db = fresh
        return self._gain_db

    def _read(self) -> float | None:
        try:
            output = subprocess.run(
                ["pactl", "-f", "json", "get-source-volume", self.source],
                capture_output=True,
                text=True,
                timeout=PACTL_TIMEOUT,
                check=True,
                env={**os.environ, "LC_ALL": "C"},
            ).stdout
            channels = json.loads(output)["volume"].values()
            raw = max(int(c["value"]) for c in channels)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
            self._complain(f"cannot read capture volume ({exc})")
            return None
        if raw <= 0:
            self._complain("capture volume is zero, keeping the last known gain")
            return None
        self._complained = False
        return _gain_of(raw)

    def _complain(self, message: str) -> None:
        if not self._complained:
            self._complained = True
            print(
                f"warning: {message}; levels stay at {self._gain_db:.2f} dB compensation",
                file=sys.stderr,
                flush=True,
            )
