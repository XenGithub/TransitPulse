"""Derive ``route_patterns``, ``pattern_stops`` and ``pattern_trips`` (T08).

A *route pattern* is one ordered list of stops served by a route in one
direction. Trips are grouped only by ``(route_id, direction_id, ordered
stop_id list)``. Running times are **not** part of the grouping: two trips
with the same stops but different times share a pattern, and their times stay
in ``stop_times`` (see ``docs/DATA_DICTIONARY.md``).

A trip whose ``direction_id`` is empty forms its own direction group; it is
never merged with direction 0 or 1.

``pattern_id`` is ``{route_id}:{direction}:{n}`` where ``direction`` is
``0``, ``1`` or ``na`` (empty) and ``n`` starts at 1. Patterns inside one
route/direction are numbered in order of their smallest ``trip_id``, so the
same feed always gives the same IDs. ``representative_trip_id`` is that
smallest ``trip_id``, kept only as a convenient reference.

This module must not import Streamlit.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass

NO_DIRECTION = "na"


class PatternError(Exception):
    """Raised when patterns cannot be derived consistently."""


@dataclass(frozen=True)
class Pattern:
    pattern_id: str
    route_id: str
    direction_id: int | None
    representative_trip_id: str
    stop_ids: tuple[str, ...]
    trip_ids: tuple[str, ...]


@dataclass(frozen=True)
class PatternSummary:
    """Row counts printed by the build."""

    trips: int
    trips_without_stop_times: int
    route_patterns: int
    pattern_stops: int
    pattern_trips: int


def derive_patterns(connection: sqlite3.Connection) -> tuple[list[Pattern], int]:
    """Group trips into patterns; also return how many trips have no stop_times."""
    sequences: dict[str, list[str]] = defaultdict(list)
    for trip_id, stop_id in connection.execute(
        "SELECT trip_id, stop_id FROM stop_times ORDER BY trip_id, stop_sequence"
    ):
        sequences[trip_id].append(stop_id)

    groups: dict[tuple[str, int | None, tuple[str, ...]], list[str]] = defaultdict(list)
    without_stop_times = 0
    for trip_id, route_id, direction_id in connection.execute(
        "SELECT trip_id, route_id, direction_id FROM trips ORDER BY trip_id"
    ):
        stops = sequences.get(trip_id)
        if not stops:
            without_stop_times += 1
            continue
        groups[(route_id, direction_id, tuple(stops))].append(trip_id)

    by_direction: dict[tuple[str, int | None], list[tuple[tuple[str, ...], list[str]]]] = (
        defaultdict(list)
    )
    for (route_id, direction_id, stops), trip_ids in groups.items():
        by_direction[(route_id, direction_id)].append((stops, sorted(trip_ids)))

    patterns: list[Pattern] = []
    for (route_id, direction_id), members in sorted(
        by_direction.items(), key=lambda item: (item[0][0], _direction_label(item[0][1]))
    ):
        members.sort(key=lambda member: member[1][0])
        for number, (stops, trip_ids) in enumerate(members, start=1):
            patterns.append(
                Pattern(
                    pattern_id=f"{route_id}:{_direction_label(direction_id)}:{number}",
                    route_id=route_id,
                    direction_id=direction_id,
                    representative_trip_id=trip_ids[0],
                    stop_ids=stops,
                    trip_ids=tuple(trip_ids),
                )
            )
    return patterns, without_stop_times


def _direction_label(direction_id: int | None) -> str:
    return NO_DIRECTION if direction_id is None else str(direction_id)


def build_patterns(connection: sqlite3.Connection) -> PatternSummary:
    """Derive patterns and insert them into the three pattern tables."""
    patterns, without_stop_times = derive_patterns(connection)
    connection.executemany(
        "INSERT INTO route_patterns (pattern_id, route_id, direction_id, "
        "representative_trip_id, stop_count) VALUES (?, ?, ?, ?, ?)",
        [
            (p.pattern_id, p.route_id, p.direction_id, p.representative_trip_id, len(p.stop_ids))
            for p in patterns
        ],
    )
    connection.executemany(
        "INSERT INTO pattern_stops (pattern_id, position, stop_id) VALUES (?, ?, ?)",
        [
            (p.pattern_id, position, stop_id)
            for p in patterns
            for position, stop_id in enumerate(p.stop_ids, start=1)
        ],
    )
    connection.executemany(
        "INSERT INTO pattern_trips (pattern_id, trip_id) VALUES (?, ?)",
        [(p.pattern_id, trip_id) for p in patterns for trip_id in p.trip_ids],
    )

    expected = {
        "route_patterns": len(patterns),
        "pattern_stops": sum(len(p.stop_ids) for p in patterns),
        "pattern_trips": sum(len(p.trip_ids) for p in patterns),
    }
    for table, count in expected.items():
        (stored,) = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        if stored != count:
            raise PatternError(f"{table}: derived {count}, stored {stored}")
    (trips,) = connection.execute("SELECT COUNT(*) FROM trips").fetchone()
    if expected["pattern_trips"] + without_stop_times != trips:
        raise PatternError(
            f"pattern_trips {expected['pattern_trips']} + trips without stop_times "
            f"{without_stop_times} != trips {trips}"
        )
    return PatternSummary(
        trips=trips,
        trips_without_stop_times=without_stop_times,
        route_patterns=expected["route_patterns"],
        pattern_stops=expected["pattern_stops"],
        pattern_trips=expected["pattern_trips"],
    )
