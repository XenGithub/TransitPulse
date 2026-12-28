"""Derive the ``walk_links`` table (T08).

A walk link says "a passenger may walk from stop A to stop B". It is
*directional*: A->B and B->A are separate rows.

Sources, applied in this order:

1. **Proximity.** Every pair of boarding stops (``location_type`` 0 or empty)
   whose straight-line distance is at most ``radius_m`` gets a link in both
   directions. ``distance_m`` is the raw Haversine distance (no detour
   factor) and ``distance_method`` is ``straight_line_estimate``.
2. **Explicit GTFS transfers** between two different stops, with no route or
   trip fields, override proximity *for that direction only*:

   * ``transfer_type`` 3 (not possible) removes the link from_stop -> to_stop;
   * ``transfer_type`` 0/1/2 (or empty, which GTFS reads as 0) keeps or adds
     the link from_stop -> to_stop and records ``source_transfer_row_id``,
     even beyond ``radius_m``. It never adds the reverse link by itself.

Transfer rows that are *not* turned into walk links, and why:

* same-stop rows (``from_stop_id == to_stop_id``): a walk link to itself is
  not a walk; the rule stays in ``transfers`` for routing (T09);
* rows with route or trip fields: they constrain particular rides, so they
  stay in ``transfers`` for routing (T09);
* rows that reference a non-boarding location other than a station
  (entrance, node, boarding area) or a station with no located boarding
  child: counted and reported, never dropped silently. A *type 3* row of
  this kind stops the build, because ignoring it could let a proximity link
  bypass a forbidden transfer.

Station-level rows (owner decision, option A): an endpoint that is a station
(``location_type`` 1) stands for every boarding stop whose ``parent_station``
is that station. The row is expanded into links child -> child, in the row's
direction only, with ``source_transfer_row_id`` set; type 3 removes those
links instead. A rule written for two specific stops is more specific than a
station rule, so stop-level rows are applied after station-level rows and win
for the same direction. Two rows of the same level for one direction stop the
build.

``transfer_type`` 4 and 5 (in-seat transfers) and unknown values stop the
build: they must not be read as an ordinary walk.

This module must not import Streamlit.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from transitpulse import geo

DISTANCE_METHOD = "straight_line_estimate"
WALKABLE_TRANSFER_TYPES = (0, 1, 2)
FORBIDDEN_TRANSFER_TYPE = 3
SUPPORTED_TRANSFER_TYPES = (*WALKABLE_TRANSFER_TYPES, FORBIDDEN_TRANSFER_TYPE)


class WalkLinkError(Exception):
    """Raised when walk links cannot be derived without guessing."""


@dataclass(frozen=True)
class WalkLinkSummary:
    """What happened while deriving walk links; printed by the build."""

    boarding_stops: int
    stops_without_coordinates: int
    proximity_links: int
    transfer_links_added: int
    transfer_links_matched: int
    forbidden_links_removed: int
    station_transfer_rows: int
    unexpandable_transfer_rows: int
    same_stop_transfer_rows: int
    specific_transfer_rows: int
    total_links: int
    isolated_boarding_stops: int


@dataclass(frozen=True)
class _Link:
    distance_m: float
    source_transfer_row_id: int | None


def _boarding_stops(connection: sqlite3.Connection) -> tuple[dict[str, tuple[float, float]], int]:
    """Boarding stops with coordinates, and how many have no coordinates."""
    located: dict[str, tuple[float, float]] = {}
    missing = 0
    rows = connection.execute(
        "SELECT stop_id, stop_lat, stop_lon FROM stops "
        "WHERE location_type IS NULL OR location_type = 0"
    )
    for stop_id, lat, lon in rows:
        if lat is None or lon is None:
            missing += 1
        else:
            located[stop_id] = (lat, lon)
    return located, missing


def _station_children(
    connection: sqlite3.Connection, located: dict[str, tuple[float, float]]
) -> dict[str, list[str]]:
    """Located boarding child stops of every station, sorted by stop_id."""
    children: dict[str, list[str]] = {
        station_id: []
        for (station_id,) in connection.execute(
            "SELECT stop_id FROM stops WHERE location_type = 1"
        )
    }
    for child_id, station_id in connection.execute(
        "SELECT stop_id, parent_station FROM stops "
        "WHERE parent_station IS NOT NULL AND (location_type IS NULL OR location_type = 0) "
        "ORDER BY stop_id"
    ):
        if station_id in children and child_id in located:
            children[station_id].append(child_id)
    return children


def _endpoint(
    stop_id: str,
    located: dict[str, tuple[float, float]],
    children: dict[str, list[str]],
) -> tuple[list[str], bool] | None:
    """Boarding stops an endpoint stands for, and whether it is a station.

    ``None`` means the endpoint cannot be turned into boarding stops.
    """
    if stop_id in located:
        return [stop_id], False
    if children.get(stop_id):
        return children[stop_id], True
    return None


def derive_walk_links(
    connection: sqlite3.Connection, radius_m: float
) -> tuple[dict[tuple[str, str], _Link], WalkLinkSummary]:
    """Compute walk links in memory; nothing is written."""
    stops, missing = _boarding_stops(connection)
    children = _station_children(connection, stops)
    links: dict[tuple[str, str], _Link] = {
        (a, b): _Link(distance, None)
        for a, b, distance in geo.pairs_within(
            ((stop_id, lat, lon) for stop_id, (lat, lon) in stops.items()), radius_m
        )
    }
    proximity = len(links)

    station_rows = unexpandable = same_stop = specific = 0
    # (level, row_id, from, to, kind); level 0 = station rule, 1 = stop rule.
    rules: list[tuple[int, int, str, str, int]] = []
    transfers = connection.execute(
        "SELECT transfer_row_id, from_stop_id, to_stop_id, from_route_id, to_route_id, "
        "from_trip_id, to_trip_id, transfer_type FROM transfers ORDER BY transfer_row_id"
    )
    for row_id, from_stop, to_stop, *specific_ids, transfer_type in transfers:
        kind = 0 if transfer_type is None else transfer_type
        if kind not in SUPPORTED_TRANSFER_TYPES:
            raise WalkLinkError(
                f"transfers row {row_id}: transfer_type {kind} is not supported as a walk"
            )
        if from_stop is None or to_stop is None or any(v is not None for v in specific_ids):
            specific += 1
            continue
        if from_stop == to_stop:
            same_stop += 1
            continue
        source = _endpoint(from_stop, stops, children)
        target = _endpoint(to_stop, stops, children)
        if source is None or target is None:
            if kind == FORBIDDEN_TRANSFER_TYPE:
                raise WalkLinkError(
                    f"transfers row {row_id}: forbidden transfer references a location "
                    "that cannot be mapped to boarding stops"
                )
            unexpandable += 1
            continue
        (from_ids, from_is_station), (to_ids, to_is_station) = source, target
        level = 0 if from_is_station or to_is_station else 1
        station_rows += level == 0
        rules.extend((level, row_id, a, b, kind) for a in from_ids for b in to_ids if a != b)

    added = matched = removed = 0
    owner: dict[tuple[str, str], tuple[int, int]] = {}  # key -> (level, row_id)
    for level, row_id, a, b, kind in sorted(rules):
        key = (a, b)
        if key in owner and owner[key][0] == level:
            raise WalkLinkError(
                f"transfers rows {owner[key][1]} and {row_id} both set {a} -> {b}"
            )
        owner[key] = (level, row_id)
        if kind == FORBIDDEN_TRANSFER_TYPE:
            if links.pop(key, None) is not None:
                removed += 1
            continue
        if key in links:
            matched += 1
            distance = links[key].distance_m
        else:
            added += 1
            (lat1, lon1), (lat2, lon2) = stops[a], stops[b]
            distance = geo.haversine_m(lat1, lon1, lat2, lon2)
        links[key] = _Link(distance, row_id)

    linked = {stop for key in links for stop in key}
    summary = WalkLinkSummary(
        boarding_stops=len(stops) + missing,
        stops_without_coordinates=missing,
        proximity_links=proximity,
        transfer_links_added=added,
        transfer_links_matched=matched,
        forbidden_links_removed=removed,
        station_transfer_rows=station_rows,
        unexpandable_transfer_rows=unexpandable,
        same_stop_transfer_rows=same_stop,
        specific_transfer_rows=specific,
        total_links=len(links),
        isolated_boarding_stops=len(set(stops) - linked),
    )
    return links, summary


def build_walk_links(connection: sqlite3.Connection, radius_m: float) -> WalkLinkSummary:
    """Derive walk links and insert them into ``walk_links``."""
    links, summary = derive_walk_links(connection, radius_m)
    connection.executemany(
        "INSERT INTO walk_links (from_stop_id, to_stop_id, distance_m, distance_method, "
        "source_transfer_row_id) VALUES (?, ?, ?, ?, ?)",
        [
            (a, b, link.distance_m, DISTANCE_METHOD, link.source_transfer_row_id)
            for (a, b), link in sorted(links.items())
        ],
    )
    (stored,) = connection.execute("SELECT COUNT(*) FROM walk_links").fetchone()
    if stored != summary.total_links:
        raise WalkLinkError(f"walk_links: derived {summary.total_links}, stored {stored}")
    return summary
