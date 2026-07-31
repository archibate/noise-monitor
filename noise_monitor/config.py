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

# The mic is not calibrated against a sound level meter, so the stored dB(A)
# is gain-compensated dBFS(A) shifted by this constant.  +42.6 is the old +70
# minus the -27.4 dB the slider sat at when that number was picked, so readings
# carry on unbroken.  Changing it does not rewrite old rows.
DB_OFFSET = float(os.environ.get("NOISE_DB_OFFSET", "42.6"))

# A reading older than this means the collector daemon is not running.
STALE_SECONDS = int(os.environ.get("NOISE_STALE_SECONDS", "10"))

# One row per second is ~25 bytes, so a month of history costs ~65 MB.
# Set to 0 to keep everything forever.
RETENTION_DAYS = int(os.environ.get("NOISE_RETENTION_DAYS", "30"))
