"""Project-wide configuration constants.

Kept intentionally minimal for the T03 skeleton. Add tunable constants here as
later tasks need them (for example routing or fare parameters); do not add
algorithm parameters or business logic before the task that requires them.
"""

from pathlib import Path

# Application timezone. GTFS service times are interpreted in the agency
# timezone; TransitPulse operates in Jakarta local time (see AGENTS.md).
APP_TIMEZONE = "Asia/Jakarta"

# --- Project paths -------------------------------------------------------
# PROJECT_ROOT points at the repository root (three parents up from this file:
# config.py -> transitpulse -> src -> <root>).
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
REFERENCE_DATA_DIR = DATA_DIR / "reference"
