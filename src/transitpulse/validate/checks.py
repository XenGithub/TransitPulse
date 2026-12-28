"""GTFS structure and data-quality checks (T06).

Every check returns a :class:`CheckResult` with:

* ``status``: ``pass``, ``fail`` or ``not_applicable`` (for example when an
  optional file is not in the feed);
* ``severity``: ``critical``, ``warning`` or ``info``. It is fixed per check
  and says how serious a ``fail`` is. Only critical failures should stop the
  pipeline (see ``transitpulse.validate.report.exit_code``);
* ``count``: how many problems were found, plus up to ``MAX_EXAMPLES``
  examples so a person can find them in the source file.

The checks only *read* data. They never repair, drop, or coerce values. Every
table is read with ``dtype=str`` and ``keep_default_na=False``, so IDs keep
leading zeros and empty cells stay empty strings instead of becoming NaN.
ZIP archives are opened read-only.

Line numbers in examples count the header as line 1 and assume the file has no
blank lines.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import pandas as pd

from transitpulse import config

Status = Literal["pass", "fail", "not_applicable"]
Severity = Literal["critical", "warning", "info"]

MAX_EXAMPLES = 5

DAY_COLUMNS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

# Files the GTFS Schedule Reference marks as required. stops.txt is
# conditionally required (required unless locations.geojson exists). At least
# one of SERVICE_FILES must exist. Every other file is optional or extra and
# must never fail the run.
REQUIRED_FILES = ("agency.txt", "routes.txt", "trips.txt", "stop_times.txt")
SERVICE_FILES = ("calendar.txt", "calendar_dates.txt")

# File names defined by the GTFS Schedule Reference. Used only to label files
# in the report as "optional" or "extra"; extra files are never a failure.
KNOWN_GTFS_FILES = frozenset(
    {
        "agency.txt", "stops.txt", "routes.txt", "trips.txt", "stop_times.txt",
        "calendar.txt", "calendar_dates.txt", "fare_attributes.txt", "fare_rules.txt",
        "timeframes.txt", "rider_categories.txt", "fare_media.txt", "fare_products.txt",
        "fare_leg_rules.txt", "fare_leg_join_rules.txt", "fare_transfer_rules.txt",
        "areas.txt", "stop_areas.txt", "networks.txt", "route_networks.txt", "shapes.txt",
        "frequencies.txt", "transfers.txt", "pathways.txt", "levels.txt",
        "location_groups.txt", "location_group_stops.txt", "locations.geojson",
        "booking_rules.txt", "translations.txt", "feed_info.txt", "attributions.txt",
    }
)

# Columns that must exist when the file is present. stop_times.stop_id and the
# two time columns are conditionally required in GTFS; this project does not
# support GTFS-Flex, so they are treated as required columns.
REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "agency.txt": ("agency_name", "agency_url", "agency_timezone"),
    "stops.txt": ("stop_id",),
    "routes.txt": ("route_id", "route_type"),
    "trips.txt": ("route_id", "service_id", "trip_id"),
    "stop_times.txt": ("trip_id", "stop_sequence", "stop_id", "arrival_time", "departure_time"),
    "calendar.txt": ("service_id", *DAY_COLUMNS, "start_date", "end_date"),
    "calendar_dates.txt": ("service_id", "date", "exception_type"),
    "frequencies.txt": ("trip_id", "start_time", "end_time", "headway_secs"),
    "transfers.txt": ("transfer_type",),
    "shapes.txt": ("shape_id", "shape_pt_lat", "shape_pt_lon", "shape_pt_sequence"),
}

# Columns whose values must not be empty. Times, dates, coordinates and
# headways are checked by their own value checks instead.
REQUIRED_VALUES: dict[str, tuple[str, ...]] = {
    "agency.txt": ("agency_name", "agency_url", "agency_timezone"),
    "stops.txt": ("stop_id",),
    "routes.txt": ("route_id", "route_type"),
    "trips.txt": ("route_id", "service_id", "trip_id"),
    "stop_times.txt": ("trip_id", "stop_sequence", "stop_id"),
    "calendar.txt": ("service_id",),
    "calendar_dates.txt": ("service_id",),
    "frequencies.txt": ("trip_id",),
    "shapes.txt": ("shape_id", "shape_pt_sequence"),
}

# Primary keys. The stop_times key (trip_id, stop_sequence) has its own check.
PRIMARY_KEYS: dict[str, tuple[str, ...]] = {
    "agency.txt": ("agency_id",),
    "stops.txt": ("stop_id",),
    "routes.txt": ("route_id",),
    "trips.txt": ("trip_id",),
    "calendar.txt": ("service_id",),
    "calendar_dates.txt": ("service_id", "date"),
    "frequencies.txt": ("trip_id", "start_time"),
    "shapes.txt": ("shape_id", "shape_pt_sequence"),
}

# (child file, child column, parent files, parent column). Empty child values
# are skipped here; required_values reports empty required fields.
FOREIGN_KEYS: tuple[tuple[str, str, tuple[str, ...], str], ...] = (
    ("routes.txt", "agency_id", ("agency.txt",), "agency_id"),
    ("trips.txt", "route_id", ("routes.txt",), "route_id"),
    ("trips.txt", "service_id", SERVICE_FILES, "service_id"),
    ("trips.txt", "shape_id", ("shapes.txt",), "shape_id"),
    ("stop_times.txt", "trip_id", ("trips.txt",), "trip_id"),
    ("stop_times.txt", "stop_id", ("stops.txt",), "stop_id"),
    ("stops.txt", "parent_station", ("stops.txt",), "stop_id"),
    ("frequencies.txt", "trip_id", ("trips.txt",), "trip_id"),
    ("transfers.txt", "from_stop_id", ("stops.txt",), "stop_id"),
    ("transfers.txt", "to_stop_id", ("stops.txt",), "stop_id"),
    ("transfers.txt", "from_route_id", ("routes.txt",), "route_id"),
    ("transfers.txt", "to_route_id", ("routes.txt",), "route_id"),
    ("transfers.txt", "from_trip_id", ("trips.txt",), "trip_id"),
    ("transfers.txt", "to_trip_id", ("trips.txt",), "trip_id"),
)

ALLOWED_DAY_FLAGS = frozenset({"0", "1"})
ALLOWED_EXCEPTION_TYPES = frozenset({"1", "2"})
ALLOWED_EXACT_TIMES = frozenset({"", "0", "1"})
ALLOWED_TRANSFER_TYPES = frozenset({"", "0", "1", "2", "3", "4", "5"})
# Stops, stations and entrances (location_type empty/0/1/2) need coordinates.
COORDINATE_REQUIRED_LOCATION_TYPES = frozenset({"", "0", "1", "2"})
# Allowed values from docs/DATA_DICTIONARY.md (routes.service_category).
ALLOWED_SERVICE_CATEGORIES = ("transjakarta", "mikrotrans", "transjabodetabek", "unknown")

CHECK_IDS = (
    "archive_readable",
    "required_files",
    "required_columns",
    "primary_keys_unique",
    "required_values",
    "foreign_keys",
    "stop_sequence_unique",
    "stop_times_time_format",
    "trip_endpoint_times",
    "stop_times_not_backwards",
    "frequency_windows",
    "exact_times_values",
    "transfer_types",
    "calendar_values",
    "calendar_date_plausibility",
    "service_coverage",
    "coordinates_valid",
    "coordinates_in_provisional_box",
    "service_categories",
)

_TIME_RE = re.compile(r"(\d{1,3}):([0-5]\d):([0-5]\d)")
_DATE_RE = re.compile(r"\d{8}")
_NON_NEGATIVE_INT_RE = r"\d+"
_NUMBER_RE = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"


class FeedLoadError(Exception):
    """Raised when the source is not a readable ZIP archive or folder."""


@dataclass(frozen=True)
class Feed:
    """GTFS tables as read from the source, without any changes.

    ``files`` lists every file name in the source. ``tables`` holds the .txt
    files that could be read. ``unreadable`` maps a .txt file name to the
    reason it could not be read. ``extra_fields`` maps a .txt file name to the
    rows that hold more non-empty fields than the header has columns.
    """

    source: str
    files: tuple[str, ...]
    tables: dict[str, pd.DataFrame]
    unreadable: dict[str, str]
    extra_fields: dict[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one check."""

    check_id: str
    severity: Severity
    status: Status
    description: str
    count: int
    examples: tuple[str, ...]
    note: str = ""


# --- Loading ---------------------------------------------------------------


def _read_source_bytes(path: Path) -> dict[str, bytes]:
    """Return {file name: raw bytes} from a folder or a ZIP archive."""
    if path.is_dir():
        return {item.name: item.read_bytes() for item in sorted(path.iterdir()) if item.is_file()}
    if zipfile.is_zipfile(path):
        try:
            with zipfile.ZipFile(path) as archive:  # mode "r": read-only
                return {
                    info.filename: archive.read(info)
                    for info in archive.infolist()
                    if not info.is_dir()
                }
        except (zipfile.BadZipFile, zlib.error, OSError) as exc:
            raise FeedLoadError(f"cannot read ZIP archive {path}: {exc}") from exc
    raise FeedLoadError(f"not a folder or ZIP archive: {path}")


def _fit_to_header(text: str) -> tuple[str, list[str]]:
    """Cut rows to the header width and describe the rows that lose data.

    Empty extra fields (a trailing comma) are dropped without a report. A row
    with a non-empty extra field is listed, so nothing is lost silently. Only
    the in-memory copy changes. Rows with too few fields are left as they are;
    pandas fills the missing values with empty strings.
    """
    rows = [row for row in csv.reader(io.StringIO(text, newline="")) if row]
    if not rows:
        return text, []
    width = len(rows[0])
    if all(len(row) <= width for row in rows):
        return text, []
    problems = [
        f"line {number}: {len(row)} fields, header has {width}; extra {row[width:]!r}"
        for number, row in enumerate(rows[1:], start=2)
        if any(row[width:])
    ]
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(row[:width] for row in rows)
    return buffer.getvalue(), problems


def load_feed(path: str | Path) -> Feed:
    """Read every .txt file of a GTFS feed as text columns.

    A file that is not valid UTF-8 or not valid CSV is recorded in
    ``Feed.unreadable``; the archive_readable check reports it.
    """
    source = Path(path)
    raw = _read_source_bytes(source)
    tables: dict[str, pd.DataFrame] = {}
    unreadable: dict[str, str] = {}
    extra_fields: dict[str, tuple[str, ...]] = {}
    for name, data in raw.items():
        if not name.endswith(".txt"):
            continue
        try:
            text, problems = _fit_to_header(data.decode("utf-8-sig"))
            # index_col=False: never turn the first column into the index,
            # which would shift every column when rows end with a comma.
            tables[name] = pd.read_csv(
                io.StringIO(text), dtype=str, keep_default_na=False, index_col=False
            )
        except (
            UnicodeDecodeError,
            csv.Error,
            pd.errors.ParserError,
            pd.errors.EmptyDataError,
        ) as exc:
            unreadable[name] = f"{type(exc).__name__}: {exc}"
        else:
            if problems:
                extra_fields[name] = tuple(problems)
    return Feed(str(path), tuple(sorted(raw)), tables, unreadable, extra_fields)


# --- Value parsers (return None instead of guessing) ----------------------


def parse_gtfs_time(value: str) -> int | None:
    """Convert a GTFS time ``H:MM:SS`` to seconds after service-day start.

    Hours of 24 or more are valid (service after midnight), so ``24:05:00``
    becomes 86,700 seconds. Returns ``None`` for an invalid value.
    """
    match = _TIME_RE.fullmatch(value)
    if match is None:
        return None
    hours, minutes, seconds = (int(part) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def parse_gtfs_date(value: str) -> date | None:
    """Convert a GTFS date ``YYYYMMDD`` to a date, or ``None`` if invalid."""
    if _DATE_RE.fullmatch(value) is None:
        return None
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        return None


def _valid_numbers(values: pd.Series, low: float, high: float) -> pd.Series:
    """Return floats for plain decimal strings within [low, high], else NaN.

    The regular expression accepts only plain decimal text, so values such as
    "nan", "inf" or "1_0" are invalid. ``to_numeric`` only runs on strings that
    already passed the pattern; this is a check, not a data conversion.
    """
    numeric = values.str.fullmatch(_NUMBER_RE)
    numbers = pd.to_numeric(values.where(numeric), errors="coerce")
    return numbers.where(numbers.between(low, high))


# --- Small helpers ---------------------------------------------------------


def _line(index: object) -> int:
    """File line number of a row (line 1 is the header)."""
    return int(index) + 2  # type: ignore[call-overload]


def _table(feed: Feed, name: str, *columns: str) -> pd.DataFrame | None:
    """Return the table if it was read and has all the columns, else None."""
    df = feed.tables.get(name)
    if df is None or any(column not in df.columns for column in columns):
        return None
    return df


def _finish(
    check_id: str, severity: Severity, description: str, problems: list[str], note: str = ""
) -> CheckResult:
    """Build a pass (no problems) or fail result."""
    return CheckResult(
        check_id=check_id,
        severity=severity,
        status="fail" if problems else "pass",
        description=description,
        count=len(problems),
        examples=tuple(problems[:MAX_EXAMPLES]),
        note=note,
    )


def _not_applicable(check_id: str, severity: Severity, description: str, note: str) -> CheckResult:
    return CheckResult(check_id, severity, "not_applicable", description, 0, (), note)


def _distribution(values: pd.Series) -> str:
    counts = values.value_counts().sort_index()
    return ", ".join(f"{value or '(empty)'}={count}" for value, count in counts.items())


def _ordered_stop_times(feed: Feed) -> pd.DataFrame | None:
    """stop_times rows with an integer stop_sequence, sorted within each trip.

    Adds helper columns ``_seq`` (int) and ``_line`` (file line number).
    Rows with an invalid stop_sequence are left out here; stop_sequence_unique
    reports them.
    """
    df = _table(feed, "stop_times.txt", "trip_id", "stop_sequence")
    if df is None:
        return None
    valid = df[df["stop_sequence"].str.fullmatch(_NON_NEGATIVE_INT_RE)].copy()
    valid["_seq"] = valid["stop_sequence"].astype(int)
    valid["_line"] = valid.index + 2
    return valid.sort_values(["trip_id", "_seq"], kind="stable")


# --- Structural checks -----------------------------------------------------


def check_archive_readable(feed: Feed) -> CheckResult:
    """GTFS .txt files are UTF-8 CSV; extra files never fail (DATA_SOURCES 9.1)."""
    problems = [
        f"{name}: {error}"
        for name, error in sorted(feed.unreadable.items())
        if name in KNOWN_GTFS_FILES
    ]
    problems.extend(
        f"{name} {row}"
        for name, rows in sorted(feed.extra_fields.items())
        if name in KNOWN_GTFS_FILES
        for row in rows
    )
    txt_count = sum(1 for name in feed.files if name.endswith(".txt"))
    note = f"{len(feed.tables)} of {txt_count} .txt files read as UTF-8 CSV."
    skipped = sorted(set(feed.unreadable) - KNOWN_GTFS_FILES)
    if skipped:
        note += f" Unreadable extra files, not failed: {', '.join(skipped)}."
    ragged = sorted(set(feed.extra_fields) - KNOWN_GTFS_FILES)
    if ragged:
        note += f" Extra files with extra fields, not failed: {', '.join(ragged)}."
    return _finish(
        "archive_readable", "critical", "Every GTFS .txt file is UTF-8 CSV", problems, note
    )


def check_required_files(feed: Feed) -> CheckResult:
    """GTFS-required files exist; calendar.txt or calendar_dates.txt counts."""
    present = set(feed.files)
    required = list(REQUIRED_FILES)
    if "locations.geojson" not in present:
        required.append("stops.txt")
    problems = [f"missing {name}" for name in required if name not in present]
    if not present.intersection(SERVICE_FILES):
        problems.append("missing calendar.txt and calendar_dates.txt (one is required)")
    extra = sorted(name for name in present if name not in KNOWN_GTFS_FILES)
    note = f"Extra files, not failed: {', '.join(extra)}." if extra else ""
    return _finish(
        "required_files",
        "critical",
        "GTFS-required files exist (calendar.txt or calendar_dates.txt)",
        problems,
        note,
    )


def check_required_columns(feed: Feed) -> CheckResult:
    """Required columns exist in every present file (DATA_SOURCES 9.2)."""
    problems = []
    for name, columns in REQUIRED_COLUMNS.items():
        df = feed.tables.get(name)
        if df is None:
            continue
        problems.extend(f"{name}: missing column {c}" for c in columns if c not in df.columns)
    return _finish(
        "required_columns", "critical", "Required columns exist in present files", problems
    )


def check_primary_keys(feed: Feed) -> CheckResult:
    """No duplicate primary IDs (DATA_SOURCES 9.3)."""
    problems = []
    for name, key in PRIMARY_KEYS.items():
        df = _table(feed, name, *key)
        if df is None:
            continue
        duplicates = df[df.duplicated(list(key), keep="first")]
        for index, row in duplicates.iterrows():
            values = ", ".join(f"{column}={row[column]!r}" for column in key)
            problems.append(f"{name} line {_line(index)}: duplicate {values}")
    return _finish(
        "primary_keys_unique", "critical", "Primary IDs are unique", problems
    )


def check_required_values(feed: Feed) -> CheckResult:
    """Required ID and text fields are not empty (DATA_SOURCES 9.4)."""
    problems = []
    for name, columns in REQUIRED_VALUES.items():
        df = feed.tables.get(name)
        if df is None:
            continue
        for column in columns:
            if column not in df.columns:
                continue  # reported by required_columns
            for index in df.index[df[column] == ""]:
                problems.append(f"{name} line {_line(index)}: empty {column}")
    return _finish(
        "required_values", "critical", "Required fields are not empty", problems
    )


def check_foreign_keys(feed: Feed) -> CheckResult:
    """Referenced IDs exist in their parent table (DATA_SOURCES 9.5)."""
    problems = []
    for child, column, parents, parent_column in FOREIGN_KEYS:
        df = _table(feed, child, column)
        if df is None:
            continue
        known: set[str] = set()
        for parent in parents:
            parent_df = _table(feed, parent, parent_column)
            if parent_df is not None:
                known.update(parent_df[parent_column])
        values = df[column]
        target = " or ".join(f"{parent}.{parent_column}" for parent in parents)
        for index in df.index[(values != "") & ~values.isin(known)]:
            problems.append(
                f"{child} line {_line(index)}: {column}={values[index]!r} not in {target}"
            )
    return _finish(
        "foreign_keys", "critical", "Referenced IDs exist", problems
    )


# --- stop_times checks -----------------------------------------------------


def check_stop_sequence(feed: Feed) -> CheckResult:
    """stop_sequence is a non-negative integer and unique within each trip."""
    check_id, severity = "stop_sequence_unique", "critical"
    description = "stop_sequence is an integer and unique per trip"
    df = _table(feed, "stop_times.txt", "trip_id", "stop_sequence")
    ordered = _ordered_stop_times(feed)
    if df is None or ordered is None:
        return _not_applicable(check_id, severity, description, "stop_times columns missing.")
    problems = [
        f"stop_times.txt line {_line(index)}: stop_sequence={df.at[index, 'stop_sequence']!r}"
        " is not a non-negative integer"
        for index in df.index[~df["stop_sequence"].str.fullmatch(_NON_NEGATIVE_INT_RE)]
    ]
    duplicates = ordered[ordered.duplicated(["trip_id", "_seq"], keep="first")]
    for row in duplicates.to_dict("records"):
        problems.append(
            f"stop_times.txt line {row['_line']}: trip_id={row['trip_id']!r} repeats"
            f" stop_sequence={row['_seq']}"
        )
    return _finish(check_id, severity, description, problems)


def check_time_format(feed: Feed) -> CheckResult:
    """Non-empty arrival/departure times use H:MM:SS; 24:00:00+ is valid."""
    check_id, severity = "stop_times_time_format", "critical"
    description = "arrival/departure times are H:MM:SS (24:00:00 or later is valid)"
    df = feed.tables.get("stop_times.txt")
    if df is None:
        return _not_applicable(check_id, severity, description, "stop_times.txt not read.")
    problems = []
    over_24h = 0
    for column in ("arrival_time", "departure_time"):
        if column not in df.columns:
            continue
        for index, value in df[column].items():
            if value == "":
                continue
            seconds = parse_gtfs_time(value)
            if seconds is None:
                problems.append(f"stop_times.txt line {_line(index)}: {column}={value!r}")
            elif seconds >= 24 * 3600:
                over_24h += 1
    note = f"{over_24h} time value(s) at or after 24:00:00 (valid, kept as is)."
    return _finish(check_id, severity, description, problems, note)


def check_trip_endpoint_times(feed: Feed) -> CheckResult:
    """The first and last stop of every trip have both times (GTFS rule)."""
    check_id, severity = "trip_endpoint_times", "critical"
    description = "First and last stop of each trip have arrival and departure times"
    ordered = _ordered_stop_times(feed)
    if ordered is None or not {"arrival_time", "departure_time"} <= set(ordered.columns):
        return _not_applicable(check_id, severity, description, "stop_times columns missing.")
    problems = []
    for trip_id, group in ordered.groupby("trip_id", sort=True):
        endpoints = [("first", group.iloc[0])]
        if len(group) > 1:
            endpoints.append(("last", group.iloc[-1]))
        for label, row in endpoints:
            for column in ("arrival_time", "departure_time"):
                if row[column] == "":
                    problems.append(
                        f"trip_id={trip_id!r} {label} stop (stop_sequence={row['_seq']}):"
                        f" empty {column}"
                    )
    return _finish(check_id, severity, description, problems)


def check_stop_times_not_backwards(feed: Feed) -> CheckResult:
    """Along stop_sequence, times never decrease; departure >= arrival.

    Empty times (allowed between timepoints) are skipped. Each value is
    compared with the last non-empty time before it in the same trip.
    """
    check_id, severity = "stop_times_not_backwards", "critical"
    description = "Times never go backwards within a trip"
    ordered = _ordered_stop_times(feed)
    if ordered is None or not {"arrival_time", "departure_time"} <= set(ordered.columns):
        return _not_applicable(check_id, severity, description, "stop_times columns missing.")
    problems = []
    for trip_id, group in ordered.groupby("trip_id", sort=True):
        previous: int | None = None
        previous_text = ""
        for row in group.to_dict("records"):
            reasons = []
            for column in ("arrival_time", "departure_time"):
                seconds = parse_gtfs_time(row[column])
                if seconds is None:
                    continue
                if previous is not None and seconds < previous:
                    reasons.append(f"{column} {row[column]} is before {previous_text}")
                previous, previous_text = seconds, row[column]
            if reasons:
                problems.append(
                    f"stop_times.txt line {row['_line']}: trip_id={trip_id!r}"
                    f" stop_sequence={row['_seq']}: " + "; ".join(reasons)
                )
    return _finish(check_id, severity, description, problems)


# --- frequencies and transfers ---------------------------------------------


def check_frequency_windows(feed: Feed) -> CheckResult:
    """Valid start/end times, end_time after start_time, headway_secs > 0."""
    check_id, severity = "frequency_windows", "critical"
    description = "frequencies: end_time after start_time and headway_secs > 0"
    df = _table(feed, "frequencies.txt", "start_time", "end_time", "headway_secs")
    if df is None:
        reason = (
            "frequencies.txt not in feed (optional file)."
            if "frequencies.txt" not in feed.tables
            else "frequencies.txt columns missing (see required_columns)."
        )
        return _not_applicable(check_id, severity, description, reason)
    problems = []
    headways: list[int] = []
    for index, row in df.iterrows():
        where = f"frequencies.txt line {_line(index)}"
        start = parse_gtfs_time(row["start_time"])
        end = parse_gtfs_time(row["end_time"])
        if start is None:
            problems.append(f"{where}: start_time={row['start_time']!r} is not H:MM:SS")
        if end is None:
            problems.append(f"{where}: end_time={row['end_time']!r} is not H:MM:SS")
        if start is not None and end is not None and end <= start:
            problems.append(
                f"{where}: end_time {row['end_time']} is not after start_time {row['start_time']}"
            )
        headway = row["headway_secs"]
        if re.fullmatch(_NON_NEGATIVE_INT_RE, headway) and int(headway) > 0:
            headways.append(int(headway))
        else:
            problems.append(f"{where}: headway_secs={headway!r} is not a positive integer")
    note = f"headway_secs range {min(headways)}..{max(headways)} s." if headways else ""
    return _finish(check_id, severity, description, problems, note)


def check_exact_times(feed: Feed) -> CheckResult:
    """frequencies.exact_times is empty, 0 or 1."""
    check_id, severity = "exact_times_values", "warning"
    description = "frequencies.exact_times is empty, 0 or 1"
    df = feed.tables.get("frequencies.txt")
    if df is None:
        return _not_applicable(
            check_id, severity, description, "frequencies.txt not in feed (optional file)."
        )
    if "exact_times" not in df.columns:
        return _finish(
            check_id, severity, description, [], "Column absent; GTFS default is 0 for all rows."
        )
    problems = [
        f"frequencies.txt line {_line(index)}: exact_times={value!r}"
        for index, value in df["exact_times"].items()
        if value not in ALLOWED_EXACT_TIMES
    ]
    note = f"Distribution: {_distribution(df['exact_times'])}."
    return _finish(check_id, severity, description, problems, note)


def check_transfer_types(feed: Feed) -> CheckResult:
    """transfer_type is empty or 0-5; min_transfer_time is a non-negative int."""
    check_id, severity = "transfer_types", "critical"
    description = "transfers: transfer_type empty or 0-5; min_transfer_time >= 0"
    df = _table(feed, "transfers.txt", "transfer_type")
    if df is None:
        reason = (
            "transfers.txt not in feed (optional file)."
            if "transfers.txt" not in feed.tables
            else "transfer_type column missing (see required_columns)."
        )
        return _not_applicable(check_id, severity, description, reason)
    problems = [
        f"transfers.txt line {_line(index)}: transfer_type={value!r}"
        for index, value in df["transfer_type"].items()
        if value not in ALLOWED_TRANSFER_TYPES
    ]
    if "min_transfer_time" in df.columns:
        for index, value in df["min_transfer_time"].items():
            if value != "" and not re.fullmatch(_NON_NEGATIVE_INT_RE, value):
                problems.append(f"transfers.txt line {_line(index)}: min_transfer_time={value!r}")
    note = f"transfer_type distribution: {_distribution(df['transfer_type'])}."
    return _finish(check_id, severity, description, problems, note)


# --- calendar checks -------------------------------------------------------


def check_calendar_values(feed: Feed) -> CheckResult:
    """Day flags 0/1, valid YYYYMMDD dates, end >= start, exception_type 1/2."""
    check_id, severity = "calendar_values", "critical"
    description = "calendar flags 0/1, valid dates, end_date >= start_date, exception_type 1/2"
    calendar = _table(feed, "calendar.txt", *REQUIRED_COLUMNS["calendar.txt"])
    dates = _table(feed, "calendar_dates.txt", *REQUIRED_COLUMNS["calendar_dates.txt"])
    if calendar is None and dates is None:
        return _not_applicable(check_id, severity, description, "No readable calendar file.")
    problems = []
    notes = []
    if calendar is not None:
        starts, ends = [], []
        for index, row in calendar.iterrows():
            where = f"calendar.txt line {_line(index)}"
            for day in DAY_COLUMNS:
                if row[day] not in ALLOWED_DAY_FLAGS:
                    problems.append(f"{where}: {day}={row[day]!r} is not 0 or 1")
            start = parse_gtfs_date(row["start_date"])
            end = parse_gtfs_date(row["end_date"])
            if start is None:
                problems.append(f"{where}: start_date={row['start_date']!r} is not YYYYMMDD")
            if end is None:
                problems.append(f"{where}: end_date={row['end_date']!r} is not YYYYMMDD")
            if start is not None and end is not None:
                starts.append(start)
                ends.append(end)
                if end < start:
                    problems.append(f"{where}: end_date {row['end_date']} is before start_date")
        if starts:
            notes.append(f"calendar.txt covers {min(starts)} to {max(ends)}.")
    if dates is not None:
        valid_dates = []
        for index, row in dates.iterrows():
            where = f"calendar_dates.txt line {_line(index)}"
            parsed = parse_gtfs_date(row["date"])
            if parsed is None:
                problems.append(f"{where}: date={row['date']!r} is not YYYYMMDD")
            else:
                valid_dates.append(parsed)
            if row["exception_type"] not in ALLOWED_EXCEPTION_TYPES:
                problems.append(f"{where}: exception_type={row['exception_type']!r} is not 1 or 2")
        if valid_dates:
            notes.append(f"calendar_dates.txt dates {min(valid_dates)} to {max(valid_dates)}.")
    return _finish(check_id, severity, description, problems, " ".join(notes))


def check_calendar_date_plausibility(feed: Feed) -> CheckResult:
    """Service dates are not earlier than the provisional threshold."""
    check_id, severity = "calendar_date_plausibility", "warning"
    threshold = parse_gtfs_date(config.PROVISIONAL_MIN_CALENDAR_DATE)
    description = f"Service dates are not before the provisional threshold {threshold}"
    calendar = _table(feed, "calendar.txt", "service_id", "start_date")
    dates = _table(feed, "calendar_dates.txt", "service_id", "date")
    if threshold is None or (calendar is None and dates is None):
        return _not_applicable(check_id, severity, description, "No readable calendar file.")
    problems = []
    for name, df, column in (
        ("calendar.txt", calendar, "start_date"),
        ("calendar_dates.txt", dates, "date"),
    ):
        if df is None:
            continue
        for index, row in df.iterrows():
            parsed = parse_gtfs_date(row[column])
            if parsed is not None and parsed < threshold:
                problems.append(
                    f"{name} line {_line(index)}: service_id={row['service_id']!r}"
                    f" {column}={row[column]}"
                )
    note = "Threshold is provisional (owner decision, T06), not a GTFS rule. Values unchanged."
    return _finish(check_id, severity, description, problems, note)


def check_service_coverage(feed: Feed) -> CheckResult:
    """Each service_id used by trips has at least one active day."""
    check_id, severity = "service_coverage", "warning"
    description = "Every trip service_id has an active day in calendar or calendar_dates"
    trips = _table(feed, "trips.txt", "service_id")
    if trips is None:
        return _not_applicable(check_id, severity, description, "trips.service_id missing.")
    active: set[str] = set()
    calendar = _table(feed, "calendar.txt", *REQUIRED_COLUMNS["calendar.txt"])
    if calendar is not None:
        for row in calendar.to_dict("records"):
            start = parse_gtfs_date(row["start_date"])
            end = parse_gtfs_date(row["end_date"])
            runs_some_day = any(row[day] == "1" for day in DAY_COLUMNS)
            if runs_some_day and start is not None and end is not None and start <= end:
                active.add(row["service_id"])
    dates = _table(feed, "calendar_dates.txt", "service_id", "exception_type")
    if dates is not None:
        active.update(dates.loc[dates["exception_type"] == "1", "service_id"])
    used = sorted(set(trips["service_id"]) - {""})
    problems = [
        f"service_id={service!r} has no active day" for service in used if service not in active
    ]
    note = ""
    if "calendar_dates.txt" not in feed.files:
        note = (
            "calendar_dates.txt is absent: the feed defines no service exceptions,"
            " so service on public holidays is unknown."
        )
    return _finish(check_id, severity, description, problems, note)


# --- coordinate checks -----------------------------------------------------


def check_coordinates_valid(feed: Feed) -> CheckResult:
    """Coordinates are present where required, numeric, and within range."""
    check_id, severity = "coordinates_valid", "critical"
    description = "Stop/shape coordinates present where required, numeric, in -90..90/-180..180"
    stops = feed.tables.get("stops.txt")
    shapes = _table(feed, "shapes.txt", "shape_pt_lat", "shape_pt_lon")
    if stops is None and shapes is None:
        return _not_applicable(check_id, severity, description, "No stops or shapes table.")
    problems = []
    targets = []
    if stops is not None:
        if "location_type" in stops.columns:
            required = stops["location_type"].isin(COORDINATE_REQUIRED_LOCATION_TYPES)
        else:
            required = pd.Series(True, index=stops.index)
        for column in ("stop_lat", "stop_lon"):
            if column not in stops.columns and required.any():
                problems.append(f"stops.txt: missing column {column}")
        if {"stop_lat", "stop_lon"} <= set(stops.columns):
            targets.append(("stops.txt", stops, "stop_lat", "stop_lon", required))
    if shapes is not None:
        targets.append(
            ("shapes.txt", shapes, "shape_pt_lat", "shape_pt_lon", pd.Series(True, shapes.index))
        )
    for name, df, lat_column, lon_column, required in targets:
        for column, low, high in ((lat_column, -90, 90), (lon_column, -180, 180)):
            values = df[column]
            empty = values == ""
            numbers = _valid_numbers(values, low, high)
            for index in df.index[empty & required]:
                problems.append(f"{name} line {_line(index)}: empty {column}")
            for index in df.index[~empty & numbers.isna()]:
                problems.append(
                    f"{name} line {_line(index)}: {column}={values[index]!r}"
                    f" is not a number in {low}..{high}"
                )
    return _finish(check_id, severity, description, problems)


def check_coordinates_in_box(feed: Feed) -> CheckResult:
    """Valid coordinates fall inside the provisional Jakarta box."""
    check_id, severity = "coordinates_in_provisional_box", "warning"
    lat_low, lat_high = config.PROVISIONAL_LAT_RANGE
    lon_low, lon_high = config.PROVISIONAL_LON_RANGE
    description = (
        f"Coordinates inside provisional box lat {lat_low}..{lat_high}, lon {lon_low}..{lon_high}"
    )
    targets = (
        ("stops.txt", "stop_lat", "stop_lon"),
        ("shapes.txt", "shape_pt_lat", "shape_pt_lon"),
    )
    problems = []
    found_table = False
    for name, lat_column, lon_column in targets:
        df = _table(feed, name, lat_column, lon_column)
        if df is None:
            continue
        found_table = True
        lat = _valid_numbers(df[lat_column], -90, 90)
        lon = _valid_numbers(df[lon_column], -180, 180)
        valid = lat.notna() & lon.notna()
        inside = lat.between(lat_low, lat_high) & lon.between(lon_low, lon_high)
        for index in df.index[valid & ~inside]:
            problems.append(
                f"{name} line {_line(index)}: ({df.at[index, lat_column]},"
                f" {df.at[index, lon_column]})"
            )
    if not found_table:
        return _not_applicable(check_id, severity, description, "No coordinate columns.")
    note = "Box is provisional (owner decision, T05). Points are reported, not removed."
    return _finish(check_id, severity, description, problems, note)


# --- reference data --------------------------------------------------------


def check_service_categories(feed: Feed, categories_path: Path | None) -> CheckResult:
    """service_categories.csv covers every route with an allowed category."""
    check_id, severity = "service_categories", "warning"
    description = "Every route has an allowed service_category; non-unknown cites evidence"
    routes = _table(feed, "routes.txt", "route_id")
    if categories_path is None or not Path(categories_path).is_file():
        return _not_applicable(check_id, severity, description, "No category file supplied.")
    if routes is None:
        return _not_applicable(check_id, severity, description, "routes.route_id missing.")
    path = Path(categories_path)
    try:
        categories = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    except (UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        return _finish(check_id, severity, description, [f"{path.name}: unreadable ({exc})"])
    expected = ("route_id", "service_category", "classification_evidence")
    missing = [column for column in expected if column not in categories.columns]
    if missing:
        problems = [f"{path.name}: missing column {column}" for column in missing]
        return _finish(check_id, severity, description, problems)
    route_ids = set(routes["route_id"])
    problems = []
    for index in categories.index[categories.duplicated("route_id", keep="first")]:
        problems.append(f"{path.name} line {_line(index)}: duplicate route_id")
    for index, row in categories.iterrows():
        where = f"{path.name} line {_line(index)}"
        category = row["service_category"]
        if category not in ALLOWED_SERVICE_CATEGORIES:
            problems.append(f"{where}: service_category={category!r} is not allowed")
        elif category != "unknown" and row["classification_evidence"] == "":
            problems.append(f"{where}: {category} has no classification_evidence")
        if row["route_id"] not in route_ids:
            problems.append(f"{where}: route_id={row['route_id']!r} is not in routes.txt")
    for route_id in sorted(route_ids - set(categories["route_id"])):
        problems.append(f"routes.txt route_id={route_id!r} has no row in {path.name}")
    note = f"Categories: {_distribution(categories['service_category'])}."
    return _finish(check_id, severity, description, problems, note)


# --- Runner ----------------------------------------------------------------


def run_checks(feed: Feed, categories_path: Path | None = None) -> list[CheckResult]:
    """Run every check in CHECK_IDS order and return their results."""
    return [
        check_archive_readable(feed),
        check_required_files(feed),
        check_required_columns(feed),
        check_primary_keys(feed),
        check_required_values(feed),
        check_foreign_keys(feed),
        check_stop_sequence(feed),
        check_time_format(feed),
        check_trip_endpoint_times(feed),
        check_stop_times_not_backwards(feed),
        check_frequency_windows(feed),
        check_exact_times(feed),
        check_transfer_types(feed),
        check_calendar_values(feed),
        check_calendar_date_plausibility(feed),
        check_service_coverage(feed),
        check_coordinates_valid(feed),
        check_coordinates_in_box(feed),
        check_service_categories(feed, categories_path),
    ]
