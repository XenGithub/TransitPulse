"""Straight-line distance and nearby-stop utilities (T08).

Every distance here is a *straight-line estimate* on a sphere. It is not a
pedestrian route: streets, crossings and barriers are ignored.

Finding nearby stops without comparing every stop with every other stop:
the map is cut into a grid of cells at least ``radius_m`` wide in both
directions. Two stops closer than ``radius_m`` can then only be in the same
cell or in one of the eight neighbouring cells, so each stop is compared only
with the stops in those nine cells. Haversine is still the final, exact
filter; the grid only picks candidates.

This module must not import Streamlit.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable

#: Mean Earth radius in metres (IUGG mean radius R1).
EARTH_RADIUS_M = 6_371_008.8

#: Length of one degree of latitude on the sphere above (about 111,195 m).
METRES_PER_DEGREE_LAT = math.pi / 180 * EARTH_RADIUS_M

#: Small extra width for grid cells. A great-circle distance between two
#: points on the same latitude is very slightly shorter than the distance
#: along that latitude line, so cells are made 1% wider to be safe. Wider
#: cells only add candidates; they never change which pairs are kept.
GRID_SAFETY_FACTOR = 1.01

#: (stop_id, latitude, longitude)
Point = tuple[str, float, float]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Straight-line (great-circle) distance in metres between two WGS84 points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    h = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def grid_cell_deg(radius_m: float, max_abs_lat: float) -> tuple[float, float]:
    """Cell size ``(lat_deg, lon_deg)`` so that every cell is >= ``radius_m`` wide.

    One degree of longitude gets shorter away from the equator: it is
    ``METRES_PER_DEGREE_LAT * cos(latitude)`` metres long. The cell width in
    longitude is therefore divided by ``cos`` of the *largest* absolute
    latitude in the data, where a degree of longitude is shortest.
    """
    if radius_m <= 0:
        raise ValueError("radius_m must be positive")
    if not 0 <= max_abs_lat < 90:
        raise ValueError("max_abs_lat must be in [0, 90)")
    lat_deg = radius_m / METRES_PER_DEGREE_LAT * GRID_SAFETY_FACTOR
    lon_deg = (
        radius_m
        / (METRES_PER_DEGREE_LAT * math.cos(math.radians(max_abs_lat)))
        * GRID_SAFETY_FACTOR
    )
    return lat_deg, lon_deg


def stops_within(
    lat: float, lon: float, points: Iterable[Point], radius_m: float
) -> list[tuple[str, float]]:
    """Stops at most ``radius_m`` from ``(lat, lon)`` as ``(stop_id, distance_m)``.

    Sorted by distance, then by ``stop_id`` for ties. One query checks every
    point once, which is fast enough for a single lookup (about 8,000 stops);
    the grid in :func:`pairs_within` is for comparing all stops with each other.
    """
    if radius_m < 0:
        raise ValueError("radius_m must not be negative")
    found = []
    for stop_id, stop_lat, stop_lon in points:
        distance = haversine_m(lat, lon, stop_lat, stop_lon)
        if distance <= radius_m:
            found.append((distance, stop_id))
    found.sort()
    return [(stop_id, distance) for distance, stop_id in found]


def pairs_within(points: Iterable[Point], radius_m: float) -> list[tuple[str, str, float]]:
    """All ordered pairs ``(a, b, distance_m)`` with ``distance_m <= radius_m``.

    Both directions are returned (A->B and B->A). A point is never paired
    with itself, and two rows with the same ``stop_id`` are not paired.
    """
    items = list(points)
    if not items:
        return []
    max_abs_lat = max(abs(lat) for _, lat, _ in items)
    lat_deg, lon_deg = grid_cell_deg(radius_m, max_abs_lat)

    grid: dict[tuple[int, int], list[Point]] = defaultdict(list)
    for point in items:
        _, lat, lon = point
        grid[(math.floor(lat / lat_deg), math.floor(lon / lon_deg))].append(point)

    pairs: list[tuple[str, str, float]] = []
    for (row, col), members in grid.items():
        neighbours = [
            other
            for d_row in (-1, 0, 1)
            for d_col in (-1, 0, 1)
            for other in grid.get((row + d_row, col + d_col), ())
        ]
        for stop_id, lat, lon in members:
            for other_id, other_lat, other_lon in neighbours:
                if other_id == stop_id:
                    continue
                distance = haversine_m(lat, lon, other_lat, other_lon)
                if distance <= radius_m:
                    pairs.append((stop_id, other_id, distance))
    pairs.sort()
    return pairs
