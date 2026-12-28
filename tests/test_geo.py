"""Offline tests for straight-line distance and the grid index (T08).

Hand calculations (R = 6,371,008.8 m):

* one degree of latitude = pi / 180 * R = 111,195.08 m, so 0.001 degree of
  latitude is 111.195 m;
* at latitude 6.2 degrees, cos(6.2 deg) = 0.994151, so one degree of
  longitude is 111,195.08 * 0.994151 = 110,544.7 m, and 0.0027 degree of
  longitude is about 298.47 m (just under 300 m).
"""

from __future__ import annotations

import math
import random

import pytest

from transitpulse import geo


def test_one_thousandth_degree_latitude_at_equator() -> None:
    assert geo.haversine_m(0.0, 0.0, 0.001, 0.0) == pytest.approx(111.195, abs=0.001)


def test_same_point_is_zero_metres() -> None:
    assert geo.haversine_m(-6.2, 106.8, -6.2, 106.8) == 0.0


def test_distance_is_symmetric() -> None:
    a_to_b = geo.haversine_m(-6.2, 106.8, -6.21, 106.83)
    b_to_a = geo.haversine_m(-6.21, 106.83, -6.2, 106.8)
    assert a_to_b == pytest.approx(b_to_a, rel=1e-12)


def test_east_west_pair_just_under_300_m_in_jakarta() -> None:
    assert geo.haversine_m(-6.2, 106.8, -6.2, 106.8027) == pytest.approx(298.47, abs=0.05)


def test_grid_cell_is_corrected_for_latitude() -> None:
    lat_deg, lon_deg = geo.grid_cell_deg(300, 6.2)
    # Without the correction a cell would be 300 / 111,195.08 = 0.002698 degree
    # wide, which is *narrower* than the 0.0027 degree pair above.
    assert lat_deg >= 300 / 111_195.08
    assert lon_deg >= 300 / 110_544.7
    assert lon_deg > 0.0027


@pytest.mark.parametrize("bad", [0, -1])
def test_grid_rejects_non_positive_radius(bad: float) -> None:
    with pytest.raises(ValueError):
        geo.grid_cell_deg(bad, 6.2)


def test_radius_boundary_is_inclusive() -> None:
    points = [("A", -6.2, 106.8), ("B", -6.2009, 106.8)]
    exact = geo.haversine_m(-6.2, 106.8, -6.2009, 106.8)
    assert {(a, b) for a, b, _ in geo.pairs_within(points, exact)} == {("A", "B"), ("B", "A")}
    assert geo.pairs_within(points, exact - 1e-6) == []


def test_pair_just_under_300_m_is_found_wherever_it_sits_in_a_cell() -> None:
    _, lon_deg = geo.grid_cell_deg(300, 6.2)
    base = math.floor(106.8 / lon_deg) * lon_deg
    for step in range(21):
        lon = base + lon_deg * step / 20 + 1e-9
        pairs = geo.pairs_within([("A", -6.2, lon), ("B", -6.2, lon + 0.0027)], 300)
        assert [(a, b) for a, b, _ in pairs] == [("A", "B"), ("B", "A")], step


def test_no_self_links_even_for_duplicate_ids() -> None:
    points = [("A", -6.2, 106.8), ("A", -6.2, 106.8), ("B", -6.2, 106.8001)]
    assert all(a != b for a, b, _ in geo.pairs_within(points, 300))


def test_empty_input() -> None:
    assert geo.pairs_within([], 300) == []


# --- stops_within -------------------------------------------------------------
# From (-6.2, 106.8): N at 0.0009 deg lat = 100.08 m, M at 0.0018 deg lat =
# 200.15 m, F at 0.0027 deg lon = 298.47 m, X at 0.01 deg lon = 1,105.4 m.
NEARBY = [
    ("F", -6.2, 106.8027),
    ("X", -6.2, 106.81),
    ("M", -6.2018, 106.8),
    ("N", -6.2009, 106.8),
]


def test_stops_within_sorted_by_distance() -> None:
    found = geo.stops_within(-6.2, 106.8, NEARBY, 300)
    assert [stop_id for stop_id, _ in found] == ["N", "M", "F"]
    assert [d for _, d in found] == pytest.approx([100.08, 200.15, 298.47], abs=0.05)


def test_stops_within_radius_boundary_is_inclusive() -> None:
    exact = geo.haversine_m(-6.2, 106.8, -6.2018, 106.8)
    assert [s for s, _ in geo.stops_within(-6.2, 106.8, NEARBY, exact)] == ["N", "M"]
    assert [s for s, _ in geo.stops_within(-6.2, 106.8, NEARBY, exact - 1e-6)] == ["N"]


def test_stops_within_empty_result() -> None:
    assert geo.stops_within(-6.2, 106.8, NEARBY, 50) == []
    assert geo.stops_within(-6.2, 106.8, [], 300) == []


def test_grid_matches_brute_force() -> None:
    rng = random.Random(8)
    points = [
        (f"S{i:03d}", rng.uniform(-6.25, -6.20), rng.uniform(106.80, 106.85)) for i in range(300)
    ]
    brute = sorted(
        (a, b, geo.haversine_m(lat1, lon1, lat2, lon2))
        for a, lat1, lon1 in points
        for b, lat2, lon2 in points
        if a != b and geo.haversine_m(lat1, lon1, lat2, lon2) <= 300
    )
    assert brute  # the sample really contains close pairs
    assert geo.pairs_within(points, 300) == brute
