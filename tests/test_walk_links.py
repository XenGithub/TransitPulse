"""Offline tests for walk links (T08).

The network is built by hand in an in-memory database. Distances at
latitude 6.2 degrees (see tests/test_geo.py for the arithmetic):

* A (-6.2, 106.8)    to B (-6.2, 106.8027): 0.0027 deg lon = 298.5 m  -> linked
* A                  to D (-6.2009, 106.8): 0.0009 deg lat = 100.1 m  -> linked
* B                  to D: sqrt(100.1^2 + 298.5^2) = 314.8 m          -> not linked
* A                  to C (-6.2, 106.81):   0.01 deg lon  = 1,105.4 m -> not linked
* E (-6.3, 106.9) is far from everything                              -> isolated
* S (-6.2, 106.8001) is a station (location_type 1), 11 m from A      -> never linked
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest

from transitpulse import db
from transitpulse.ingest import walk_links

STOPS = [
    ("A", -6.2, 106.8, 0),
    ("B", -6.2, 106.8027, 0),
    ("C", -6.2, 106.81, 0),
    ("D", -6.2009, 106.8, None),
    ("E", -6.3, 106.9, 0),
    ("S", -6.2, 106.8001, 1),
]


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    conn = db.connect(":memory:")
    db.create_schema(conn)
    conn.executemany(
        "INSERT INTO stops (stop_id, stop_lat, stop_lon, location_type) VALUES (?, ?, ?, ?)",
        STOPS,
    )
    conn.execute("INSERT INTO routes (route_id, service_category) VALUES ('R1', 'unknown')")
    yield conn
    conn.close()


def add_transfers(conn: sqlite3.Connection, rows: list[tuple]) -> None:
    conn.executemany(
        "INSERT INTO transfers (transfer_row_id, from_stop_id, to_stop_id, from_route_id, "
        "transfer_type) VALUES (?, ?, ?, ?, ?)",
        rows,
    )


def stored(conn: sqlite3.Connection) -> dict[tuple[str, str], tuple]:
    return {
        (a, b): (distance, method, row_id)
        for a, b, distance, method, row_id in conn.execute(
            "SELECT from_stop_id, to_stop_id, distance_m, distance_method, "
            "source_transfer_row_id FROM walk_links"
        )
    }


def test_proximity_links_both_directions_no_station_no_self(connection) -> None:
    summary = walk_links.build_walk_links(connection, 300)
    links = stored(connection)
    assert set(links) == {("A", "B"), ("B", "A"), ("A", "D"), ("D", "A")}
    assert links[("A", "B")][0] == pytest.approx(298.47, abs=0.05)
    assert links[("A", "D")][0] == pytest.approx(100.08, abs=0.05)
    assert {method for _, method, _ in links.values()} == {"straight_line_estimate"}
    assert summary.boarding_stops == 5
    assert summary.proximity_links == 4
    assert summary.isolated_boarding_stops == 2  # C and E


def test_transfer_rules_are_directional(connection) -> None:
    add_transfers(
        connection,
        [
            (1, "A", "C", None, 0),  # adds A->C only, beyond 300 m
            (2, "B", "A", None, 3),  # removes B->A only
            (3, "A", "S", None, 0),  # station without children: counted, not linked
            (4, "A", "A", None, 1),  # same stop: stays in transfers for T09
            (5, "A", "B", "R1", 0),  # route-specific: stays in transfers for T09
            (6, "D", "A", None, 2),  # matches an existing proximity link
        ],
    )
    summary = walk_links.build_walk_links(connection, 300)
    links = stored(connection)
    assert set(links) == {("A", "B"), ("A", "D"), ("D", "A"), ("A", "C")}
    assert ("C", "A") not in links
    assert ("B", "A") not in links
    assert links[("A", "C")][0] == pytest.approx(1105.4, abs=0.1)
    assert links[("A", "C")][2] == 1
    assert links[("D", "A")][2] == 6
    assert links[("A", "B")][2] is None
    assert summary.transfer_links_added == 1
    assert summary.transfer_links_matched == 1
    assert summary.forbidden_links_removed == 1
    assert summary.station_transfer_rows == 0
    assert summary.unexpandable_transfer_rows == 1
    assert summary.same_stop_transfer_rows == 1
    assert summary.specific_transfer_rows == 1
    assert summary.total_links == 4
    assert summary.isolated_boarding_stops == 1  # only E


def test_empty_transfer_type_means_zero(connection) -> None:
    add_transfers(connection, [(1, "A", "C", None, None)])
    walk_links.build_walk_links(connection, 300)
    assert ("A", "C") in stored(connection)


@pytest.mark.parametrize("kind", [4, 5, 9])
def test_unsupported_transfer_type_stops_the_build(connection, kind: int) -> None:
    add_transfers(connection, [(1, "A", "B", None, kind)])
    with pytest.raises(walk_links.WalkLinkError, match="not supported"):
        walk_links.build_walk_links(connection, 300)


def test_forbidden_transfer_at_childless_station_stops_the_build(connection) -> None:
    add_transfers(connection, [(1, "S", "A", None, 3)])
    with pytest.raises(walk_links.WalkLinkError, match="cannot be mapped"):
        walk_links.build_walk_links(connection, 300)


# --- Station-level transfers (option A) ----------------------------------------
# Same stops, plus stations P1 (children A, D) and P2 (children B, C).
# Child pairs P1 -> P2 and their straight-line distances:
#   A->B 298.5 m (already a proximity link), A->C 1,105.4 m,
#   D->B sqrt(100.08^2 + 298.47^2) = 314.8 m, D->C sqrt(100.08^2 + 1105.4^2) = 1,109.9 m.


@pytest.fixture
def stations(connection) -> sqlite3.Connection:
    connection.executemany(
        "INSERT INTO stops (stop_id, stop_lat, stop_lon, location_type) VALUES (?, ?, ?, 1)",
        [("P1", -6.2, 106.8), ("P2", -6.2, 106.805)],
    )
    connection.execute("UPDATE stops SET parent_station = 'P1' WHERE stop_id IN ('A', 'D')")
    connection.execute("UPDATE stops SET parent_station = 'P2' WHERE stop_id IN ('B', 'C')")
    return connection


def test_station_row_expands_to_child_links_in_its_direction(stations) -> None:
    add_transfers(stations, [(1, "P1", "P2", None, 0)])
    summary = walk_links.build_walk_links(stations, 300)
    links = stored(stations)
    for key in [("A", "B"), ("A", "C"), ("D", "B"), ("D", "C")]:
        assert links[key][2] == 1, key
    assert links[("A", "C")][0] == pytest.approx(1105.4, abs=0.1)
    assert links[("D", "B")][0] == pytest.approx(314.8, abs=0.1)
    assert links[("D", "C")][0] == pytest.approx(1109.9, abs=0.1)
    # The reverse direction is not created by the row.
    assert links[("B", "A")][2] is None  # proximity link, untouched
    assert ("C", "A") not in links and ("B", "D") not in links
    assert summary.station_transfer_rows == 1
    assert summary.transfer_links_added == 3
    assert summary.transfer_links_matched == 1


def test_forbidden_station_row_removes_child_links_in_its_direction(stations) -> None:
    add_transfers(stations, [(1, "P1", "P2", None, 3)])
    summary = walk_links.build_walk_links(stations, 300)
    links = stored(stations)
    assert ("A", "B") not in links
    assert ("B", "A") in links
    assert summary.forbidden_links_removed == 1


def test_station_to_own_child_makes_no_self_link(stations) -> None:
    add_transfers(stations, [(1, "P1", "A", None, 0)])
    walk_links.build_walk_links(stations, 300)
    links = stored(stations)
    assert ("A", "A") not in links
    assert links[("D", "A")][2] == 1


def test_stop_rule_wins_over_station_rule(stations) -> None:
    add_transfers(stations, [(1, "P1", "P2", None, 3), (2, "A", "B", None, 0)])
    walk_links.build_walk_links(stations, 300)
    links = stored(stations)
    assert links[("A", "B")][2] == 2
    assert ("D", "B") not in links


def test_conflicting_rows_for_one_direction_stop_the_build(connection) -> None:
    add_transfers(connection, [(1, "A", "B", None, 0), (2, "A", "B", None, 3)])
    with pytest.raises(walk_links.WalkLinkError, match="both set"):
        walk_links.build_walk_links(connection, 300)


def test_schema_rejects_self_link_and_other_methods(connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO walk_links VALUES ('A', 'A', 0, 'straight_line_estimate', NULL)"
        )
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("INSERT INTO walk_links VALUES ('A', 'B', 1, 'street_path', NULL)")


def test_derived_table_columns(connection) -> None:
    assert db.table_columns(connection, "walk_links") == [
        "from_stop_id",
        "to_stop_id",
        "distance_m",
        "distance_method",
        "source_transfer_row_id",
    ]
    assert db.table_columns(connection, "route_patterns") == [
        "pattern_id",
        "route_id",
        "direction_id",
        "representative_trip_id",
        "stop_count",
    ]
    assert db.table_columns(connection, "pattern_stops") == ["pattern_id", "position", "stop_id"]
    assert db.table_columns(connection, "pattern_trips") == ["pattern_id", "trip_id"]
