"""Project-wide configuration constants.

Kept intentionally minimal for the T03 skeleton. Add tunable constants here as
later tasks need them (for example routing or fare parameters); do not add
algorithm parameters or business logic before the task that requires them.
"""

from pathlib import Path

# Application timezone. GTFS service times are interpreted in the agency
# timezone; TransitPulse operates in Jakarta local time (see AGENTS.md).
APP_TIMEZONE = "Asia/Jakarta"

# --- Official GTFS source ------------------------------------------------
# Official PPID information page that publishes the Transjakarta GTFS Static
# feed (see docs/DATA_SOURCES.md section 2). The direct archive URL must be
# copied from the official "Unduh" action in section H of this page, not
# assumed from any third-party project.
GTFS_SOURCE_PAGE = "https://ppid.transjakarta.co.id/informasi/berkala"

# Direct archive URL for the GTFS Static ZIP. Copied by the owner from the
# href of the official section H "Unduh" link on GTFS_SOURCE_PAGE on
# 2026-12-28; not taken from any third-party project.
GTFS_ARCHIVE_URL: str | None = "https://ppid.transjakarta.co.id/informasi/berkala/gtfs"

# --- Project paths -------------------------------------------------------
# PROJECT_ROOT points at the repository root (three parents up from this file:
# config.py -> transitpulse -> src -> <root>).
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
REFERENCE_DATA_DIR = DATA_DIR / "reference"
