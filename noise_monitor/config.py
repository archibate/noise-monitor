"""Runtime configuration, all overridable through the environment."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DB_PATH = Path(os.environ.get("NOISE_DB_PATH", PROJECT_ROOT / "data" / "noise.db")).expanduser()

SAMPLE_RATE = int(os.environ.get("NOISE_SAMPLE_RATE", "48000"))

# None -> PipeWire default source (ALC298 Analog on this machine).
DEVICE = os.environ.get("NOISE_DEVICE") or None

# The PipeWire source whose capture gain gets subtracted back out, so moving
# the volume slider no longer moves the readings.
PULSE_SOURCE = os.environ.get("NOISE_PULSE_SOURCE", "@DEFAULT_SOURCE@")

# dB(A) = gain-compensated dBFS(A) + an offset that belongs to the microphone,
# so it is looked up by source name rather than fixed.  Keys are matched as
# substrings of the PipeWire source; the first hit wins.
#
# EM-01: the datasheet gives -13 dBFS at 1 kHz but names neither the reference
# level nor the gain; read as the usual 94 dB SPL at full input gain, full
# scale is 94 + 13 = 107 dB SPL.  The reading holds together: the rated
# -84 dBFS(A) self noise then lands at 23 dB(A), where a good electret belongs,
# and the other candidate gain would put it at an impossible 53.  Unit spread
# is +-2 dB, which is the accuracy of the whole thing until a 94 dB calibrator
# says otherwise.
#
# Built-in: measured against the EM-01, both mics recording the same 20 seconds
# of music side by side.  The gap wandered 2.8 dB across that take, which is
# this microphone's own accuracy.  Readings from before it was calibrated sat
# on an arbitrary offset 6 dB low and do not match.
DB_OFFSETS = {
    "EVERSOLO_EM-01": 107.0,
    "pci-0000_00_1f.3": 48.5,
}
DB_OFFSET_UNKNOWN = 107.0  # an unlisted mic is more likely a good one than not

_ENV_OFFSET = os.environ.get("NOISE_DB_OFFSET")


def db_offset(source: str) -> float:
    """Offset for whichever microphone this source is."""
    if _ENV_OFFSET:
        return float(_ENV_OFFSET)
    for key, offset in DB_OFFSETS.items():
        if key in source:
            return offset
    return DB_OFFSET_UNKNOWN

# A reading older than this means the collector daemon is not running.
STALE_SECONDS = int(os.environ.get("NOISE_STALE_SECONDS", "10"))

# One row per second is ~25 bytes, so a month of history costs ~65 MB.
# Set to 0 to keep everything forever.
RETENTION_DAYS = int(os.environ.get("NOISE_RETENTION_DAYS", "30"))
