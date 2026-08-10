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

# dB(A) = gain-compensated dBFS(A) + this.  The EVERSOLO EM-01 datasheet gives
# -13 dBFS at 1 kHz but names neither the reference level nor the gain; read as
# the usual 94 dB SPL at full input gain, full scale is 94 + 13 = 107 dB SPL.
# The reading holds together: the rated -84 dBFS(A) self noise then lands at
# 23 dB(A), where a good electret belongs, and the other candidate gain would
# put it at an impossible 53.  Unit spread is +-2 dB, which is the accuracy of
# the whole thing until a 94 dB calibrator says otherwise.
# Readings taken before the EM-01 sat on an arbitrary offset and do not match.
DB_OFFSET = float(os.environ.get("NOISE_DB_OFFSET", "107.0"))

# A reading older than this means the collector daemon is not running.
STALE_SECONDS = int(os.environ.get("NOISE_STALE_SECONDS", "10"))

# One row per second is ~25 bytes, so a month of history costs ~65 MB.
# Set to 0 to keep everything forever.
RETENTION_DAYS = int(os.environ.get("NOISE_RETENTION_DAYS", "30"))
