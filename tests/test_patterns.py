"""Offline tests for route patterns (T08).

Hand-built trips on route R1 (stop order in brackets):

* T1 dir 0 [A, B, C], departs 08:00; T2 dir 0 [A, B, C], departs 09:00 and
  runs slower -> same pattern R1:0:1 (times are not part of the grouping)
* T3 dir 0 [A, C]    -> R1:0:2 (different stop order)
* T4 dir 1 [C, B, A] -> R1:1:1 (different direction)
* T5 dir empty [A, B, C] -> R1:na:1 (empty direction is its own group)
* T6 has no stop_times -> no pattern

Expected: 4 patterns, 3 + 2 + 3 + 3 = 11 pattern_stops, 5 pattern_trips.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest

from transitpulse import db
from transitpulse.ingest import patterns

TRIPS = [("T1", 0), ("T2", 0), ("T3", 0), ("T4", 1), ("T5", None), ("T6", 0)]
# (trip_id, stop_sequence, stop_id, arrival_s); sequences are not 1, 2, 3 and
# rows are inserted out of order on purpose.
STOP_TIMES = [
    ("T1", 30, "C", 29_400),
    ("T1", 10, "A", 28_800),
    ("T1", 20, "B", 29_100),
    ("T2", 1, "A", 32_400),
    ("T2", 2, "B", 33_000),
    ("T2", 3, "C", 33_600),
    ("T3", 1, "A", 36_000),
    ("T3", 2, "C", 36_600),
    ("T4", 1, "C", 40_000),
    ("T4", 2, "B", 40_300),
    ("T4", 3, "A", 40_600),
    ("T5", 1, "A", 50_000),
    ("T5", 2, "B", 50_300),
    ("T5", 3, "C", 50_600),
]


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    conn = db.connect(":memory:")
    db.create_schema(conn)
    conn.executemany(
        "INSERT INTO stops (stop_id, stop_lat, stop_lon, location_type) VALUES (?, -6.2, 106.8, 0)",
        [("A",), ("B",), ("C",)],
    )
    conn.execute("INSERT INTO routes (route_id, service_category) VALUES ('R1', 'unknown')")
    conn.executemany(
        "INSERT INTO trips (trip_id, route_id, service_id, direction_id) VALUES (?, 'R1', 'WD', ?)",
        TRIPS,
    )
    conn.executemany(
        "INSERT INTO stop_times (trip_id, stop_sequence, stop_id, arrival_s, departure_s) "
        "VALUES (?, ?, ?, ?, ?)",
        [(t, s, stop, arr, arr) for t, s, stop, arr in STOP_TIMES],
    )
    yield conn
    conn.close()


def test_pattern_rows(connection) -> None:
    summary = patterns.build_patterns(connection)
    assert connection.execute(
        "SELECT pattern_id, route_id, direction_id, representative_trip_id, stop_count "
        "FROM route_patterns ORDER BY pattern_id"
    ).fetchall() == [
        ("R1:0:1", "R1", 0, "T1", 3),
        ("R1:0:2", "R1", 0, "T3", 2),
        ("R1:1:1", "R1", 1, "T4", 3),
        ("R1:na:1", "R1", None, "T5", 3),
    ]
    assert summary.route_patterns == 4
    assert summary.pattern_stops == 11
    assert summary.pattern_trips == 5
    assert summary.trips == 6
    assert summary.trips_without_stop_times == 1


def test_same_stops_different_times_share_one_pattern(connection) -> None:
    patterns.build_patterns(connection)
    assert connection.execute(
        "SELECT trip_id FROM pattern_trips WHERE pattern_id = 'R1:0:1' ORDER BY trip_id"
    ).fetchall() == [("T1",), ("T2",)]


def test_pattern_stops_follow_stop_sequence(connection) -> None:
    patterns.build_patterns(connection)
    assert connection.execute(
        "SELECT position, stop_id FROM pattern_stops WHERE pattern_id = 'R1:0:1' "
        "ORDER BY position"
    ).fetchall() == [(1, "A"), (2, "B"), (3, "C")]
    assert connection.execute(
        "SELECT stop_id FROM pattern_stops WHERE pattern_id = 'R1:1:1' ORDER BY position"
    ).fetchall() == [("C",), ("B",), ("A",)]


def test_every_trip_with_stop_times_has_exactly_one_pattern(connection) -> None:
    patterns.build_patterns(connection)
    rows = connection.execute(
        "SELECT t.trip_id, COUNT(pt.pattern_id) FROM trips t "
        "LEFT JOIN pattern_trips pt ON pt.trip_id = t.trip_id GROUP BY t.trip_id ORDER BY 1"
    ).fetchall()
    assert rows == [("T1", 1), ("T2", 1), ("T3", 1), ("T4", 1), ("T5", 1), ("T6", 0)]


def test_times_stay_in_stop_times(connection) -> None:
    patterns.build_patterns(connection)
    columns = db.table_columns(connection, "pattern_stops")
    assert not any(name.endswith("_s") for name in columns)
