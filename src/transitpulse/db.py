"""SQLite schema and connection helpers (T07).

The schema follows ``docs/DATA_DICTIONARY.md``:

* GTFS identifiers are ``TEXT`` so leading zeros are kept.
* Times are ``INTEGER`` seconds from the service-day start; values above
  86,399 (after midnight) are valid.
* Dates in application tables are ISO ``YYYY-MM-DD`` text.
* Nullable source fields stay nullable; nothing is filled with a guess.

One database holds exactly one feed version. Foreign keys are
``DEFERRABLE INITIALLY DEFERRED`` so rows can be inserted in any order inside
one transaction; SQLite checks them at ``COMMIT``.

This module must not import Streamlit.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

_FK = "DEFERRABLE INITIALLY DEFERRED"

SCHEMA_SQL = f"""
CREATE TABLE feed_versions (
    id              INTEGER PRIMARY KEY,
    downloaded_at   TEXT NOT NULL,
    source_url      TEXT NOT NULL,
    sha256          TEXT NOT NULL UNIQUE,
    feed_start_date TEXT,
    feed_end_date   TEXT
);

CREATE TABLE agency (
    agency_id       TEXT UNIQUE,
    agency_name     TEXT,
    agency_url      TEXT,
    agency_timezone TEXT,
    agency_lang     TEXT,
    agency_phone    TEXT,
    agency_fare_url TEXT
);

CREATE TABLE stops (
    stop_id             TEXT PRIMARY KEY,
    stop_name           TEXT,
    stop_lat            REAL,
    stop_lon            REAL,
    location_type       INTEGER,
    parent_station      TEXT REFERENCES stops (stop_id) {_FK},
    stop_code           TEXT,
    wheelchair_boarding INTEGER
);

CREATE TABLE routes (
    route_id                TEXT PRIMARY KEY,
    agency_id               TEXT REFERENCES agency (agency_id) {_FK},
    route_short_name        TEXT,
    route_long_name         TEXT,
    route_desc              TEXT,
    route_type              INTEGER,
    route_color             TEXT,
    route_text_color        TEXT,
    service_category        TEXT NOT NULL CHECK (
        service_category IN ('transjakarta', 'mikrotrans', 'transjabodetabek', 'unknown')
    ),
    classification_evidence TEXT
);

CREATE TABLE trips (
    trip_id       TEXT PRIMARY KEY,
    route_id      TEXT NOT NULL REFERENCES routes (route_id) {_FK},
    service_id    TEXT NOT NULL,
    trip_headsign TEXT,
    direction_id  INTEGER,
    block_id      TEXT,
    shape_id      TEXT
);

CREATE TABLE stop_times (
    trip_id       TEXT NOT NULL REFERENCES trips (trip_id) {_FK},
    stop_sequence INTEGER NOT NULL,
    stop_id       TEXT NOT NULL REFERENCES stops (stop_id) {_FK},
    arrival_s     INTEGER,
    departure_s   INTEGER,
    timepoint     INTEGER,
    pickup_type   INTEGER,
    drop_off_type INTEGER,
    PRIMARY KEY (trip_id, stop_sequence)
);

CREATE TABLE calendar (
    service_id TEXT PRIMARY KEY,
    monday     INTEGER NOT NULL,
    tuesday    INTEGER NOT NULL,
    wednesday  INTEGER NOT NULL,
    thursday   INTEGER NOT NULL,
    friday     INTEGER NOT NULL,
    saturday   INTEGER NOT NULL,
    sunday     INTEGER NOT NULL,
    start_date TEXT NOT NULL,
    end_date   TEXT NOT NULL
);

CREATE TABLE calendar_dates (
    service_id     TEXT NOT NULL,
    service_date   TEXT NOT NULL,
    exception_type INTEGER NOT NULL,
    PRIMARY KEY (service_id, service_date)
);

CREATE TABLE frequencies (
    trip_id     TEXT NOT NULL REFERENCES trips (trip_id) {_FK},
    start_s     INTEGER NOT NULL,
    end_s       INTEGER NOT NULL,
    headway_s   INTEGER NOT NULL CHECK (headway_s > 0),
    exact_times INTEGER,
    PRIMARY KEY (trip_id, start_s)
);

CREATE TABLE transfers (
    transfer_row_id   INTEGER PRIMARY KEY,
    from_stop_id      TEXT REFERENCES stops (stop_id) {_FK},
    to_stop_id        TEXT REFERENCES stops (stop_id) {_FK},
    from_route_id     TEXT REFERENCES routes (route_id) {_FK},
    to_route_id       TEXT REFERENCES routes (route_id) {_FK},
    from_trip_id      TEXT REFERENCES trips (trip_id) {_FK},
    to_trip_id        TEXT REFERENCES trips (trip_id) {_FK},
    transfer_type     INTEGER,
    min_transfer_time INTEGER
);

CREATE TABLE shapes (
    shape_id            TEXT NOT NULL,
    shape_pt_lat        REAL NOT NULL,
    shape_pt_lon        REAL NOT NULL,
    shape_pt_sequence   INTEGER NOT NULL,
    shape_dist_traveled REAL,
    PRIMARY KEY (shape_id, shape_pt_sequence)
);
"""

#: Derived tables (T08). Built from the source tables above, inside the same
#: build transaction, so they always describe the same feed version.
DERIVED_SCHEMA_SQL = f"""
CREATE TABLE walk_links (
    from_stop_id           TEXT NOT NULL REFERENCES stops (stop_id) {_FK},
    to_stop_id             TEXT NOT NULL REFERENCES stops (stop_id) {_FK},
    distance_m             REAL NOT NULL CHECK (distance_m >= 0),
    distance_method        TEXT NOT NULL CHECK (distance_method = 'straight_line_estimate'),
    source_transfer_row_id INTEGER REFERENCES transfers (transfer_row_id) {_FK},
    PRIMARY KEY (from_stop_id, to_stop_id),
    CHECK (from_stop_id <> to_stop_id)
);

CREATE TABLE route_patterns (
    pattern_id             TEXT PRIMARY KEY,
    route_id               TEXT NOT NULL REFERENCES routes (route_id) {_FK},
    direction_id           INTEGER,
    representative_trip_id TEXT NOT NULL REFERENCES trips (trip_id) {_FK},
    stop_count             INTEGER NOT NULL CHECK (stop_count > 0)
);

CREATE TABLE pattern_stops (
    pattern_id TEXT NOT NULL REFERENCES route_patterns (pattern_id) {_FK},
    position   INTEGER NOT NULL CHECK (position >= 1),
    stop_id    TEXT NOT NULL REFERENCES stops (stop_id) {_FK},
    PRIMARY KEY (pattern_id, position)
);

CREATE TABLE pattern_trips (
    pattern_id TEXT NOT NULL REFERENCES route_patterns (pattern_id) {_FK},
    trip_id    TEXT PRIMARY KEY REFERENCES trips (trip_id) {_FK}
);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    """Open a SQLite database with foreign-key enforcement switched on."""
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_schema(connection: sqlite3.Connection) -> None:
    """Create every source (T07) and derived (T08) table in an empty database."""
    connection.executescript(SCHEMA_SQL)
    connection.executescript(DERIVED_SCHEMA_SQL)


def table_columns(connection: sqlite3.Connection, table: str) -> list[str]:
    """Column names of ``table`` in schema order."""
    return [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
