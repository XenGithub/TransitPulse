"""Convert GTFS tables to database rows and insert them (T07).

Each GTFS file maps to one table through a :class:`TableSpec`. A spec lists
``(target column, source column, converter)``. Converters never guess:

* an empty cell becomes ``NULL``;
* a value that cannot be converted raises :class:`LoadError` with the file,
  line and column, so the build stops instead of storing a wrong value.

Source columns that are not in ``docs/DATA_DICTIONARY.md`` are skipped. The
raw archive keeps them for audit. Fare files and ticketing files are not
loaded in T07.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from transitpulse.validate.checks import Feed, parse_gtfs_date, parse_gtfs_time

Value = str | int | float | None
Converter = Callable[[str], Value]


class LoadError(Exception):
    """Raised when a source value cannot be stored without guessing."""


# --- Converters -------------------------------------------------------------


def to_text(value: str) -> str | None:
    """Keep text exactly as written; empty becomes None."""
    return None if value == "" else value


def to_int(value: str) -> int | None:
    """Whole number, or None when empty."""
    if value == "":
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise LoadError(f"not an integer: {value!r}") from exc


def to_real(value: str) -> float | None:
    """Decimal number, or None when empty."""
    if value == "":
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise LoadError(f"not a number: {value!r}") from exc


def to_seconds(value: str) -> int | None:
    """GTFS time ``H:MM:SS`` to service-day seconds (above 24:00:00 allowed)."""
    if value == "":
        return None
    seconds = parse_gtfs_time(value)
    if seconds is None:
        raise LoadError(f"not a GTFS time: {value!r}")
    return seconds


def to_iso_date(value: str) -> str | None:
    """GTFS date ``YYYYMMDD`` to ISO ``YYYY-MM-DD``."""
    if value == "":
        return None
    parsed = parse_gtfs_date(value)
    if parsed is None:
        raise LoadError(f"not a GTFS date: {value!r}")
    return parsed.isoformat()


# --- Table specifications ---------------------------------------------------


@dataclass(frozen=True)
class TableSpec:
    """How one GTFS file becomes one database table."""

    table: str
    source_file: str
    columns: tuple[tuple[str, str, Converter], ...]
    row_id_column: str | None = None  # 1-based source row number, if wanted


def _same(names: str, converter: Converter) -> tuple[tuple[str, str, Converter], ...]:
    """Columns whose database name equals the GTFS name."""
    return tuple((name, name, converter) for name in names.split())


_DAYS = "monday tuesday wednesday thursday friday saturday sunday"

TABLE_SPECS: tuple[TableSpec, ...] = (
    TableSpec(
        "agency",
        "agency.txt",
        _same(
            "agency_id agency_name agency_url agency_timezone agency_lang agency_phone "
            "agency_fare_url",
            to_text,
        ),
    ),
    TableSpec(
        "stops",
        "stops.txt",
        (
            ("stop_id", "stop_id", to_text),
            ("stop_name", "stop_name", to_text),
            ("stop_lat", "stop_lat", to_real),
            ("stop_lon", "stop_lon", to_real),
            ("location_type", "location_type", to_int),
            ("parent_station", "parent_station", to_text),
            ("stop_code", "stop_code", to_text),
            ("wheelchair_boarding", "wheelchair_boarding", to_int),
        ),
    ),
    TableSpec(
        "routes",
        "routes.txt",
        (
            ("route_id", "route_id", to_text),
            ("agency_id", "agency_id", to_text),
            ("route_short_name", "route_short_name", to_text),
            ("route_long_name", "route_long_name", to_text),
            ("route_desc", "route_desc", to_text),
            ("route_type", "route_type", to_int),
            ("route_color", "route_color", to_text),
            ("route_text_color", "route_text_color", to_text),
        ),
    ),
    TableSpec(
        "trips",
        "trips.txt",
        (
            ("trip_id", "trip_id", to_text),
            ("route_id", "route_id", to_text),
            ("service_id", "service_id", to_text),
            ("trip_headsign", "trip_headsign", to_text),
            ("direction_id", "direction_id", to_int),
            ("block_id", "block_id", to_text),
            ("shape_id", "shape_id", to_text),
        ),
    ),
    TableSpec(
        "stop_times",
        "stop_times.txt",
        (
            ("trip_id", "trip_id", to_text),
            ("stop_sequence", "stop_sequence", to_int),
            ("stop_id", "stop_id", to_text),
            ("arrival_s", "arrival_time", to_seconds),
            ("departure_s", "departure_time", to_seconds),
            ("timepoint", "timepoint", to_int),
            ("pickup_type", "pickup_type", to_int),
            ("drop_off_type", "drop_off_type", to_int),
        ),
    ),
    TableSpec(
        "calendar",
        "calendar.txt",
        (
            ("service_id", "service_id", to_text),
            *_same(_DAYS, to_int),
            ("start_date", "start_date", to_iso_date),
            ("end_date", "end_date", to_iso_date),
        ),
    ),
    TableSpec(
        "calendar_dates",
        "calendar_dates.txt",
        (
            ("service_id", "service_id", to_text),
            ("service_date", "date", to_iso_date),
            ("exception_type", "exception_type", to_int),
        ),
    ),
    TableSpec(
        "frequencies",
        "frequencies.txt",
        (
            ("trip_id", "trip_id", to_text),
            ("start_s", "start_time", to_seconds),
            ("end_s", "end_time", to_seconds),
            ("headway_s", "headway_secs", to_int),
            ("exact_times", "exact_times", to_int),
        ),
    ),
    TableSpec(
        "transfers",
        "transfers.txt",
        (
            *_same(
                "from_stop_id to_stop_id from_route_id to_route_id from_trip_id to_trip_id",
                to_text,
            ),
            ("transfer_type", "transfer_type", to_int),
            ("min_transfer_time", "min_transfer_time", to_int),
        ),
        row_id_column="transfer_row_id",
    ),
    TableSpec(
        "shapes",
        "shapes.txt",
        (
            ("shape_id", "shape_id", to_text),
            ("shape_pt_lat", "shape_pt_lat", to_real),
            ("shape_pt_lon", "shape_pt_lon", to_real),
            ("shape_pt_sequence", "shape_pt_sequence", to_int),
            ("shape_dist_traveled", "shape_dist_traveled", to_real),
        ),
    ),
)

#: Value used when a route has no row in the category reference CSV.
NO_CATEGORY_EVIDENCE = "no row in service_categories.csv"


# --- Reading reference data -------------------------------------------------


def read_categories(path: Path) -> dict[str, tuple[str, str | None]]:
    """Map route_id to (service_category, classification_evidence or None)."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    return {
        row.route_id: (row.service_category, to_text(row.classification_evidence))
        for row in table.itertuples(index=False)
    }


# --- Building rows ----------------------------------------------------------


def target_columns(spec: TableSpec) -> list[str]:
    """Database columns written for ``spec``, in insert order."""
    names = [target for target, _, _ in spec.columns]
    if spec.row_id_column:
        names.insert(0, spec.row_id_column)
    if spec.table == "routes":
        names += ["service_category", "classification_evidence"]
    return names


def table_rows(
    feed: Feed,
    spec: TableSpec,
    categories: Mapping[str, tuple[str, str | None]],
) -> list[tuple[Value, ...]]:
    """Convert every row of ``spec.source_file`` to a database row.

    A source column that is missing from the file gives ``NULL`` for every
    row; the T06 validator has already stopped the build if a *required*
    column is missing.
    """
    frame = feed.tables.get(spec.source_file)
    if frame is None:
        return []
    rows: list[tuple[Value, ...]] = []
    for position, record in enumerate(frame.to_dict("records")):
        values: list[Value] = []
        if spec.row_id_column:
            values.append(position + 1)
        for _, source, convert in spec.columns:
            try:
                values.append(convert(record.get(source, "")))
            except LoadError as exc:
                line = position + 2  # header is line 1
                raise LoadError(f"{spec.source_file} line {line}, {source}: {exc}") from exc
        if spec.table == "routes":
            category, evidence = categories.get(
                record["route_id"], ("unknown", NO_CATEGORY_EVIDENCE)
            )
            values += [category, evidence]
        rows.append(tuple(values))
    return rows


def feed_version_row(feed: Feed, meta: Mapping[str, str]) -> tuple[Value, ...]:
    """One feed_versions row from the download metadata and feed_info.txt."""
    start = end = None
    info = feed.tables.get("feed_info.txt")
    if info is not None and len(info) > 0:
        first = info.iloc[0]
        start = to_iso_date(first.get("feed_start_date", ""))
        end = to_iso_date(first.get("feed_end_date", ""))
    return (1, meta["downloaded_at"], meta["source_url"], meta["sha256"], start, end)


def insert_rows(
    connection: sqlite3.Connection,
    table: str,
    columns: list[str],
    rows: list[tuple[Value, ...]],
) -> None:
    """Insert rows with a parameterised statement (values are never in SQL text)."""
    placeholders = ", ".join("?" for _ in columns)
    sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
    connection.executemany(sql, rows)


def load_tables(
    connection: sqlite3.Connection,
    feed: Feed,
    meta: Mapping[str, str],
    categories: Mapping[str, tuple[str, str | None]],
) -> dict[str, int]:
    """Insert every table and return the *source* row count per table.

    The returned counts come from the source files, not from the database,
    so :func:`reconcile_counts` can compare the two independently.
    """
    insert_rows(
        connection,
        "feed_versions",
        ["id", "downloaded_at", "source_url", "sha256", "feed_start_date", "feed_end_date"],
        [feed_version_row(feed, meta)],
    )
    expected = {"feed_versions": 1}
    for spec in TABLE_SPECS:
        frame = feed.tables.get(spec.source_file)
        expected[spec.table] = 0 if frame is None else len(frame)
        rows = table_rows(feed, spec, categories)
        insert_rows(connection, spec.table, target_columns(spec), rows)
    return expected


@dataclass(frozen=True)
class CountCheck:
    """Source rows versus loaded rows for one table."""

    table: str
    source_rows: int
    loaded_rows: int

    @property
    def matches(self) -> bool:
        return self.source_rows == self.loaded_rows


def reconcile_counts(
    connection: sqlite3.Connection, expected: Mapping[str, int]
) -> list[CountCheck]:
    """Count rows in each table and pair them with the source counts.

    T07 never drops or adds rows on purpose, so every difference is
    unexplained and the build must fail on it.
    """
    checks = []
    for table, source_rows in expected.items():
        (loaded,) = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        checks.append(CountCheck(table, source_rows, loaded))
    return checks
