"""Stop search, nearby stops, routes per stop and route shapes (T12).

These functions read the SQLite database built in T07/T08. They return plain
Python data so the Streamlit pages under ``app/`` only display results.

* Stop search is a case-insensitive *partial* match on ``stop_name``. It is done
  in Python with ``str.casefold`` because SQLite ``LIKE`` ignores case only for
  ASCII letters.
* Only boarding stops (``location_type`` 0 or empty) are searched. Stations
  (``location_type`` 1) are not served by trips; they appear only as the
  parent name that tells same-named platforms apart.
* Nearby distances come from :func:`transitpulse.geo.stops_within` and are
  straight-line estimates, not walking routes.
* Scheduled GTFS data only; nothing here is live.

This module must not import Streamlit.
"""

from __future__ import annotations

import html
import math
import os
import sqlite3
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from transitpulse import config, geo

NO_NAME = "(no name)"


@dataclass(frozen=True)
class BoardingStop:
    stop_id: str
    stop_name: str | None
    lat: float
    lon: float
    parent_station: str | None
    parent_name: str | None


@dataclass(frozen=True)
class RouteRef:
    route_id: str
    route_short_name: str | None
    route_long_name: str | None


@dataclass(frozen=True)
class StopMatch:
    """One search result. ``same_name_index`` is 1-based within ``same_name_count``."""

    stop: BoardingStop
    same_name_index: int
    same_name_count: int
    routes: tuple[RouteRef, ...]


@dataclass(frozen=True)
class NearbyStop:
    stop: BoardingStop
    distance_m: float
    routes: tuple[RouteRef, ...]


@dataclass(frozen=True)
class PatternChoice:
    pattern_id: str
    route_id: str
    route_short_name: str | None
    direction_id: int | None
    first_stop_name: str | None
    last_stop_name: str | None
    stop_count: int
    #: The trips' ``trip_headsign`` when every trip of the pattern has the same one.
    headsign: str | None = None


@dataclass(frozen=True)
class PatternStop:
    position: int
    stop_id: str
    stop_name: str | None
    lat: float
    lon: float


@dataclass(frozen=True)
class FeedInfo:
    downloaded_at: str
    source_url: str
    feed_start_date: str | None
    feed_end_date: str | None


# --- Database access ---------------------------------------------------------


def database_path(environ: Mapping[str, str] | None = None) -> Path:
    """Database file: ``$TRANSITPULSE_DB`` when set, else ``config.DATABASE_PATH``."""
    env = os.environ if environ is None else environ
    value = env.get(config.DATABASE_ENV_VAR, "").strip()
    return Path(value) if value else config.DATABASE_PATH


def open_readonly(path: str | Path) -> sqlite3.Connection:
    """Open an existing database read-only. A missing file raises ``FileNotFoundError``."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"database not found: {path}")
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def load_boarding_stops(connection: sqlite3.Connection) -> list[BoardingStop]:
    """Every stop with ``location_type`` 0 or empty, with its parent station name."""
    rows = connection.execute(
        """
        SELECT s.stop_id, s.stop_name, s.stop_lat, s.stop_lon, s.parent_station, p.stop_name
        FROM stops AS s
        LEFT JOIN stops AS p ON p.stop_id = s.parent_station
        WHERE COALESCE(s.location_type, 0) = 0
          AND s.stop_lat IS NOT NULL AND s.stop_lon IS NOT NULL
        ORDER BY s.stop_id
        """
    )
    return [BoardingStop(*row) for row in rows]


def load_routes_by_stop(connection: sqlite3.Connection) -> dict[str, tuple[RouteRef, ...]]:
    """Routes whose patterns stop at each stop, sorted by short name then route_id."""
    found: dict[str, set[RouteRef]] = defaultdict(set)
    rows = connection.execute(
        """
        SELECT DISTINCT ps.stop_id, r.route_id, r.route_short_name, r.route_long_name
        FROM pattern_stops AS ps
        JOIN route_patterns AS rp ON rp.pattern_id = ps.pattern_id
        JOIN routes AS r ON r.route_id = rp.route_id
        """
    )
    for stop_id, route_id, short_name, long_name in rows:
        found[stop_id].add(RouteRef(route_id, short_name, long_name))
    return {stop_id: tuple(sorted(refs, key=_route_sort_key)) for stop_id, refs in found.items()}


def _route_sort_key(route: RouteRef) -> tuple[str, str]:
    return (route.route_short_name or "", route.route_id)


def feed_info(connection: sqlite3.Connection) -> FeedInfo | None:
    """The single feed version stored in the database, or ``None`` if there is none."""
    row = connection.execute(
        "SELECT downloaded_at, source_url, feed_start_date, feed_end_date FROM feed_versions"
    ).fetchone()
    return FeedInfo(*row) if row else None


# --- Stop search -------------------------------------------------------------


def normalise_name(name: str | None) -> str:
    """Key used to compare names: case-folded, outer spaces removed, inner runs collapsed."""
    return " ".join((name or "").split()).casefold()


def search_stops(
    stops: Sequence[BoardingStop],
    routes_by_stop: Mapping[str, tuple[RouteRef, ...]],
    query: str,
    limit: int = config.SEARCH_RESULT_LIMIT,
) -> list[StopMatch]:
    """Stops whose name contains ``query`` (case-insensitive), at most ``limit``.

    Results are sorted by name, then ``stop_id``. Stops that share a name get
    ``same_name_index`` 1..n in ``stop_id`` order, counted over *all* stops,
    so the numbering does not change when ``limit`` cuts the list.
    An empty or blank query returns no results.
    """
    needle = normalise_name(query)
    if not needle or limit <= 0:
        return []
    groups: dict[str, list[BoardingStop]] = defaultdict(list)
    for stop in sorted(stops, key=lambda s: s.stop_id):
        groups[normalise_name(stop.stop_name)].append(stop)

    matches: list[StopMatch] = []
    for key in sorted(k for k in groups if needle in k):
        members = groups[key]
        for index, stop in enumerate(members, start=1):
            matches.append(
                StopMatch(stop, index, len(members), routes_by_stop.get(stop.stop_id, ()))
            )
    return matches[:limit]


def same_name_stops(stops: Sequence[BoardingStop], stop: BoardingStop) -> list[BoardingStop]:
    """All stops with the same normalised name as ``stop`` (including it), by ``stop_id``."""
    key = normalise_name(stop.stop_name)
    return sorted(
        (s for s in stops if normalise_name(s.stop_name) == key), key=lambda s: s.stop_id
    )


def route_names(routes: Iterable[RouteRef], max_names: int | None = None) -> str:
    """Comma-separated short names (route_id when the short name is empty).

    With ``max_names``, only that many names are listed, then ``+N more``.
    """
    names = [r.route_short_name or r.route_id for r in routes]
    if max_names is not None and len(names) > max_names:
        return ", ".join(names[:max_names]) + f" +{len(names) - max_names} more"
    return ", ".join(names)


#: Route names shown in one stop-search label before ``+N more``.
LABEL_MAX_ROUTES = 5


def station_note(stop: BoardingStop) -> str | None:
    """``in <station>`` when the parent station name adds information, else ``None``."""
    if not stop.parent_name or normalise_name(stop.parent_name) == normalise_name(
        stop.stop_name
    ):
        return None
    return f"in {stop.parent_name}"


def stop_label(match: StopMatch) -> str:
    """Plain-text label for one search result; the stop ID comes last.

    Same-named stops are told apart by their number ``(i/n)`` and the routes
    that serve them. Example: ``Kampung Melayu (1/7) · Routes: 5N, 7Q · G00668``.
    """
    stop = match.stop
    name = stop.stop_name or NO_NAME
    if match.same_name_count > 1:
        name += f" ({match.same_name_index}/{match.same_name_count})"
    parts = [name]
    note = station_note(stop)
    if note:
        parts.append(note)
    routes = route_names(match.routes, LABEL_MAX_ROUTES)
    parts.append(f"Routes: {routes}" if routes else "No routes")
    parts.append(stop.stop_id)
    return " · ".join(parts)


# --- Nearby stops ------------------------------------------------------------


def nearby_stops(
    stops: Sequence[BoardingStop],
    routes_by_stop: Mapping[str, tuple[RouteRef, ...]],
    lat: float,
    lon: float,
    radius_m: float,
) -> list[NearbyStop]:
    """Stops at most ``radius_m`` (straight line, inclusive) from ``(lat, lon)``, nearest first."""
    by_id = {s.stop_id: s for s in stops}
    points = [(s.stop_id, s.lat, s.lon) for s in stops]
    return [
        NearbyStop(by_id[stop_id], distance_m, routes_by_stop.get(stop_id, ()))
        for stop_id, distance_m in geo.stops_within(lat, lon, points, radius_m)
    ]


def centre_of(stops: Sequence[BoardingStop]) -> tuple[float, float]:
    """Median latitude and longitude of ``stops``; a data-derived default map centre."""
    if not stops:
        raise ValueError("no stops")
    lats = sorted(s.lat for s in stops)
    lons = sorted(s.lon for s in stops)
    return _median(lats), _median(lons)


def _median(values: Sequence[float]) -> float:
    middle = len(values) // 2
    if len(values) % 2:
        return values[middle]
    return (values[middle - 1] + values[middle]) / 2


def view_bounds(
    lat: float, lon: float, half_width_m: float
) -> tuple[tuple[float, float], tuple[float, float]]:
    """South-west and north-east corners of a box ``half_width_m`` around a point.

    Used to open the map zoomed on one place. One degree of longitude is
    shorter away from the equator, so the longitude half-width is divided by
    ``cos(latitude)``.
    """
    if half_width_m <= 0:
        raise ValueError("half_width_m must be positive")
    d_lat = half_width_m / geo.METRES_PER_DEGREE_LAT
    d_lon = half_width_m / (geo.METRES_PER_DEGREE_LAT * math.cos(math.radians(lat)))
    return (lat - d_lat, lon - d_lon), (lat + d_lat, lon + d_lon)


def nearby_summary(total: int, drawn: int, radius_m: int) -> str:
    """One line above the nearby table. ``drawn`` is mentioned only when it is smaller."""
    stops_word = "stop" if total == 1 else "stops"
    text = f"{total} {stops_word} within {radius_m} m (straight-line estimate)."
    if total > drawn:
        text += f" Showing the {drawn} nearest on the map."
    return text


# --- Routes and patterns -----------------------------------------------------


def patterns_serving_stop(connection: sqlite3.Connection, stop_id: str) -> list[PatternChoice]:
    """Every route pattern that stops at ``stop_id``, with its first and last stop names."""
    rows = connection.execute(
        """
        SELECT rp.pattern_id, rp.route_id, r.route_short_name, rp.direction_id,
               first_stop.stop_name, last_stop.stop_name, rp.stop_count,
               (
                   SELECT CASE
                       WHEN COUNT(*) = COUNT(t.trip_headsign)
                        AND COUNT(DISTINCT t.trip_headsign) = 1
                       THEN MAX(t.trip_headsign)
                   END
                   FROM pattern_trips AS pt
                   JOIN trips AS t ON t.trip_id = pt.trip_id
                   WHERE pt.pattern_id = rp.pattern_id
               )
        FROM route_patterns AS rp
        JOIN routes AS r ON r.route_id = rp.route_id
        JOIN pattern_stops AS f ON f.pattern_id = rp.pattern_id AND f.position = 1
        JOIN stops AS first_stop ON first_stop.stop_id = f.stop_id
        JOIN pattern_stops AS l ON l.pattern_id = rp.pattern_id AND l.position = rp.stop_count
        JOIN stops AS last_stop ON last_stop.stop_id = l.stop_id
        WHERE rp.pattern_id IN (SELECT pattern_id FROM pattern_stops WHERE stop_id = ?)
        ORDER BY COALESCE(r.route_short_name, ''), rp.route_id, rp.pattern_id
        """,
        (stop_id,),
    )
    return [PatternChoice(*row) for row in rows]


def direction_text(direction_id: int | None) -> str:
    """Raw GTFS ``direction_id``; its meaning is not stated in the feed, so it is not named."""
    return "direction not stated" if direction_id is None else f"direction {direction_id}"


def route_text(choice: PatternChoice) -> str:
    return choice.route_short_name or choice.route_id


def is_loop(choice: PatternChoice) -> bool:
    """True when the first and last stop have the same name."""
    return normalise_name(choice.first_stop_name) == normalise_name(choice.last_stop_name)


def pattern_label(choice: PatternChoice) -> str:
    """Base label: ``Blok M → Kota (20 stops)`` or ``Loop from Blok M (58 stops)``."""
    first = choice.first_stop_name or NO_NAME
    last = choice.last_stop_name or NO_NAME
    stops_text = f"{choice.stop_count} stop" + ("" if choice.stop_count == 1 else "s")
    body = f"Loop from {first}" if is_loop(choice) else f"{first} → {last}"
    return f"{body} ({stops_text})"


def pattern_labels(choices: Sequence[PatternChoice]) -> list[str]:
    """Readable variant labels (without the route name) for one list of patterns.

    Extra detail is added only where it is needed, in this order:

    1. When one route has several patterns with the same first and last stop,
       each of them gets the feed's own ``trip_headsign`` (``sign: "..."``)
       when all its trips share one. Nothing is guessed from trip codes.
    2. If two labels of the same route are still equal, the raw
       ``direction_id`` is added.
    3. If two labels in the list are still equal, the ``pattern_id`` is added.
    """
    def endpoints(c: PatternChoice) -> tuple[str, str, str]:
        return (c.route_id, normalise_name(c.first_stop_name), normalise_name(c.last_stop_name))

    labels = [pattern_label(c) for c in choices]
    shared = [endpoints(c) for c in choices]
    labels = [
        f'{label} · sign: "{c.headsign}"' if c.headsign and shared.count(key) > 1 else label
        for label, c, key in zip(labels, choices, shared, strict=True)
    ]
    keyed = [(c.route_id, label) for c, label in zip(choices, labels, strict=True)]
    labels = [
        f"{label} · {direction_text(c.direction_id)}" if keyed.count(key) > 1 else label
        for label, c, key in zip(labels, choices, keyed, strict=True)
    ]
    keyed = [(c.route_id, label) for c, label in zip(choices, labels, strict=True)]
    return [
        f"{label} [{c.pattern_id}]" if keyed.count(key) > 1 else label
        for label, c, key in zip(labels, choices, keyed, strict=True)
    ]


def pattern_stop_list(connection: sqlite3.Connection, pattern_id: str) -> list[PatternStop]:
    """Stops of one pattern in travel order."""
    rows = connection.execute(
        """
        SELECT ps.position, ps.stop_id, s.stop_name, s.stop_lat, s.stop_lon
        FROM pattern_stops AS ps
        JOIN stops AS s ON s.stop_id = ps.stop_id
        WHERE ps.pattern_id = ?
        ORDER BY ps.position
        """,
        (pattern_id,),
    )
    return [PatternStop(*row) for row in rows]


def pattern_shape(connection: sqlite3.Connection, pattern_id: str) -> list[tuple[float, float]]:
    """Shape points ``(lat, lon)`` of the pattern's representative trip, in sequence order.

    Returns an empty list when that trip has no ``shape_id`` or the shape has no
    points; the page then says no shape is available instead of guessing one.
    """
    rows = connection.execute(
        """
        SELECT sh.shape_pt_lat, sh.shape_pt_lon
        FROM route_patterns AS rp
        JOIN trips AS t ON t.trip_id = rp.representative_trip_id
        JOIN shapes AS sh ON sh.shape_id = t.shape_id
        WHERE rp.pattern_id = ?
        ORDER BY sh.shape_pt_sequence
        """,
        (pattern_id,),
    )
    return [(lat, lon) for lat, lon in rows]


# --- Display helpers ---------------------------------------------------------


def format_downloaded_at(iso_timestamp: str) -> str:
    """ISO timestamp as Jakarta local time, e.g. ``2026-12-28 12:34 WIB``."""
    moment = datetime.fromisoformat(iso_timestamp)
    if moment.tzinfo is None:
        raise ValueError("downloaded_at must include a UTC offset")
    local = moment.astimezone(ZoneInfo(config.APP_TIMEZONE))
    return local.strftime("%Y-%m-%d %H:%M") + " WIB"


def validity_text(start: str | None, end: str | None) -> str:
    """Footer sentence for the feed's own start and end dates; ``None`` means not stated."""
    if start is None and end is None:
        return "Feed validity: not stated in the feed."
    if end is None:
        return f"Feed validity: from {start}; end date not stated in the feed."
    if start is None:
        return f"Feed validity: until {end}; start date not stated in the feed."
    return f"Feed validity: {start} to {end}."


def popup_html(*lines: str | None, small: str | None = None) -> str:
    """Escaped HTML for a map popup or tooltip: one escaped text line per argument.

    ``small`` (for example a stop ID) is added last in small text. Stop and
    route names come from the feed, so they are treated as text, never as
    HTML. Empty values become ``(no name)``.
    """
    text = "<br>".join(html.escape(line or NO_NAME, quote=True) for line in lines)
    if small:
        text += f"<br><small>{html.escape(small, quote=True)}</small>"
    return text
