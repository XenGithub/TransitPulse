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

# --- GTFS validation (T06) -----------------------------------------------
# PROVISIONAL coordinate box for Jakarta and its surroundings, chosen by the
# owner during T05. It is not an official service area. A stop or shape point
# outside the box is reported as a *warning* for review, never removed.
PROVISIONAL_LAT_RANGE: tuple[float, float] = (-7.0, -5.8)
PROVISIONAL_LON_RANGE: tuple[float, float] = (106.3, 107.3)

# PROVISIONAL plausibility threshold (YYYYMMDD) for calendar dates, chosen by
# the owner in T06 after T05 found a calendar start_date of 20040115. It is not
# a GTFS rule. Earlier dates are reported as a *warning*, never changed.
PROVISIONAL_MIN_CALENDAR_DATE = "20150101"

# Default location of the Markdown quality report (ignored by Git).
QUALITY_REPORT_PATH = PROCESSED_DATA_DIR / "quality_report.md"

# --- SQLite database (T07) -------------------------------------------------
# Built by `python -m transitpulse.ingest.build`. Ignored by Git. The build
# writes a temporary file next to it first and replaces this file only after
# every check passes.
DATABASE_PATH = PROCESSED_DATA_DIR / "transitpulse.sqlite"

# Environment variable that overrides DATABASE_PATH for the Streamlit app
# (T12). Tests point it at a small hand-made database.
DATABASE_ENV_VAR = "TRANSITPULSE_DB"

# --- Walk links (T08) --------------------------------------------------------
# HYPOTHESIS from docs/ALGORITHM_DESIGN.md section 6, not a measured value.
# Two boarding stops at most this far apart (straight line) get a walk link.
TRANSFER_RADIUS_M = 300

# --- Explorer (T12) ------------------------------------------------------------
# Nearby-stop radius for the Explorer, chosen by the owner in T12. It is a
# straight-line distance, not a walking route. The slider maximum matches the
# 800 m access/egress radius in docs/ALGORITHM_DESIGN.md section 6.
NEARBY_RADIUS_M = 500
NEARBY_RADIUS_MIN_M = 100
NEARBY_RADIUS_MAX_M = 800

# At most this many stop-search results are listed.
SEARCH_RESULT_LIMIT = 20

# At most this many nearby stops are drawn on the map; the text list says how
# many were found in total.
MAP_MAX_STOPS = 50
