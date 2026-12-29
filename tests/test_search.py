"""Offline tests for ``transitpulse.search`` (T12).

Each test uses a tiny database written by :func:`build_test_db` into
``tmp_path``. The rows are hand-written below, and every expected value is
hand-calculated from them, never copied from program output.

Distances: on the sphere used by ``geo.haversine_m`` (R = 6,371,008.8 m), a
pure latitude difference of 0.001 degree is R * 0.001 * pi / 180 = 111.195 m,
and 0.005 degree is 555.975 m.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import folium
import pytest

from transitpulse import config, db, geo, search

# Stops. ST1 is a station (location_type 1) and must never be a search result.
# A1 and A2 share a name (different case). B1 and E1 test HTML escaping.
STOPS = [
    # stop_id, stop_name, lat, lon, location_type, parent_station
    ("ST1", "Halte Alpha", -6.2000, 106.8000, 1, None),
    ("A1", "Alpha", -6.2000, 106.8000, 0, "ST1"),
    ("A2", "alpha", -6.1990, 106.8000, None, "ST1"),  # 111.195 m north of A1
    ("B1", "Beta <b>&", -6.2010, 106.8000, 0, None),  # 111.195 m south of A1
    ("C1", "Gamma", -6.2050, 106.8000, 0, None),  # 555.975 m south of A1
    ("D1", "Delta", -6.3000, 106.8000, 0, None),  # far away, served by no route
    ("E1", "<script>x</script>", -6.4000, 106.8000, 0, None),
]
ROUTES = [("R1", "1", "Route One"), ("R2", None, "Route Two")]
TRIPS = [
    # trip_id, route_id, direction_id, shape_id, trip_headsign
    ("T1", "R1", 0, "SH1", "Gamma via Beta"),
    ("T2", "R1", 1, None, None),
    ("T3", "R2", None, None, None),
    ("T4", "R1", 0, None, "Gamma via alpha"),
]
PATTERNS = {
    # pattern_id: (route_id, direction_id, representative_trip_id, stops in order)
    "R1:0:1": ("R1", 0, "T1", ["A1", "B1", "C1"]),
    "R1:0:2": ("R1", 0, "T4", ["A1", "A2", "C1"]),  # same first/last/count as R1:0:1
    "R1:1:1": ("R1", 1, "T2", ["C1", "B1", "A2"]),
    "R2:na:1": ("R2", None, "T3", ["B1", "A1"]),
}
# Inserted out of order on purpose: pattern_shape must sort by sequence.
SHAPES = [
    ("SH1", -6.2010, 106.8000, 2),
    ("SH1", -6.2000, 106.8000, 1),
    ("SH1", -6.2050, 106.8000, 3),
]
DOWNLOADED_AT = "2026-12-28T05:34:33+00:00"  # 12:34 in Jakarta (UTC+7)


def build_test_db(path: Path) -> Path:
    """Write the hand-made database above to ``path`` and return ``path``."""
    connection = sqlite3.connect(path)
    db.create_schema(connection)
    connection.execute(
        "INSERT INTO feed_versions (downloaded_at, source_url, sha256) VALUES (?, ?, ?)",
        (DOWNLOADED_AT, "https://example.com/gtfs", "0" * 64),
    )
    connection.executemany(
        "INSERT INTO stops (stop_id, stop_name, stop_lat, stop_lon, location_type, "
        "parent_station) VALUES (?, ?, ?, ?, ?, ?)",
        STOPS,
    )
    connection.executemany(
        "INSERT INTO routes (route_id, route_short_name, route_long_name, service_category) "
        "VALUES (?, ?, ?, 'unknown')",
        ROUTES,
    )
    connection.executemany(
        "INSERT INTO trips (trip_id, route_id, service_id, direction_id, shape_id, "
        "trip_headsign) VALUES (?, ?, 'S', ?, ?, ?)",
        TRIPS,
    )
    for pattern_id, (route_id, direction_id, trip_id, stop_ids) in PATTERNS.items():
        connection.execute(
            "INSERT INTO route_patterns VALUES (?, ?, ?, ?, ?)",
            (pattern_id, route_id, direction_id, trip_id, len(stop_ids)),
        )
        connection.executemany(
            "INSERT INTO pattern_stops VALUES (?, ?, ?)",
            [(pattern_id, pos, stop_id) for pos, stop_id in enumerate(stop_ids, start=1)],
        )
        connection.execute("INSERT INTO pattern_trips VALUES (?, ?)", (pattern_id, trip_id))
    connection.executemany(
        "INSERT INTO shapes (shape_id, shape_pt_lat, shape_pt_lon, shape_pt_sequence) "
        "VALUES (?, ?, ?, ?)",
        SHAPES,
    )
    connection.commit()
    connection.close()
    return path


@pytest.fixture()
def conn(tmp_path: Path):
    connection = search.open_readonly(build_test_db(tmp_path / "test.sqlite"))
    yield connection
    connection.close()


@pytest.fixture()
def stops(conn):
    return search.load_boarding_stops(conn)


@pytest.fixture()
def routes_by_stop(conn):
    return search.load_routes_by_stop(conn)


# --- Database access -----------------------------------------------------------


def test_database_path_uses_env_var_when_set(tmp_path: Path) -> None:
    target = tmp_path / "other.sqlite"
    assert search.database_path({config.DATABASE_ENV_VAR: str(target)}) == target


def test_database_path_falls_back_to_config_when_blank() -> None:
    assert search.database_path({config.DATABASE_ENV_VAR: "  "}) == config.DATABASE_PATH
    assert search.database_path({}) == config.DATABASE_PATH


def test_open_readonly_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        search.open_readonly(tmp_path / "missing.sqlite")


def test_open_readonly_refuses_writes(conn) -> None:
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("DELETE FROM stops")


def test_load_boarding_stops_excludes_stations(stops) -> None:
    assert [s.stop_id for s in stops] == ["A1", "A2", "B1", "C1", "D1", "E1"]
    a1 = stops[0]
    assert (a1.parent_station, a1.parent_name) == ("ST1", "Halte Alpha")


def test_feed_info_keeps_missing_dates_as_none(conn) -> None:
    info = search.feed_info(conn)
    assert info is not None
    assert info.downloaded_at == DOWNLOADED_AT
    assert (info.feed_start_date, info.feed_end_date) == (None, None)


# --- Stop search -----------------------------------------------------------------


def test_search_is_case_insensitive_and_partial(stops, routes_by_stop) -> None:
    upper = search.search_stops(stops, routes_by_stop, "ALPHA")
    partial = search.search_stops(stops, routes_by_stop, "  lph ")
    assert [m.stop.stop_id for m in upper] == ["A1", "A2"]
    assert [m.stop.stop_id for m in partial] == ["A1", "A2"]


def test_search_never_returns_a_station(stops, routes_by_stop) -> None:
    # "halte" appears only in the station name ST1.
    assert search.search_stops(stops, routes_by_stop, "halte") == []


def test_search_blank_or_no_match_returns_empty(stops, routes_by_stop) -> None:
    assert search.search_stops(stops, routes_by_stop, "   ") == []
    assert search.search_stops(stops, routes_by_stop, "zzz") == []


def test_search_sorts_by_name_and_applies_limit(stops, routes_by_stop) -> None:
    # Names containing "a": alpha (A1, A2), beta <b>&, delta, gamma -> sorted keys.
    found = search.search_stops(stops, routes_by_stop, "a", limit=3)
    assert [m.stop.stop_id for m in found] == ["A1", "A2", "B1"]
    full = search.search_stops(stops, routes_by_stop, "a", limit=20)
    assert [m.stop.stop_id for m in full] == ["A1", "A2", "B1", "D1", "C1"]


def test_duplicate_names_are_numbered_and_labelled(stops, routes_by_stop) -> None:
    a1, a2 = search.search_stops(stops, routes_by_stop, "alpha")
    assert (a1.same_name_index, a1.same_name_count) == (1, 2)
    assert (a2.same_name_index, a2.same_name_count) == (2, 2)
    # A1 is in R1:0:1, R1:0:2 (route R1, short name "1") and R2:na:1 (route R2,
    # no short name, so shown as "R2" and sorted first). The stop ID comes last.
    assert search.stop_label(a1) == "Alpha (1/2) · in Halte Alpha · Routes: R2, 1 · A1"
    # A2 is in R1:0:2 and R1:1:1 -> only route R1.
    assert search.stop_label(a2) == "alpha (2/2) · in Halte Alpha · Routes: 1 · A2"


def test_unique_name_label_has_no_counter(stops, routes_by_stop) -> None:
    (d1,) = search.search_stops(stops, routes_by_stop, "delta")
    assert search.stop_label(d1) == "Delta · No routes · D1"


def test_station_note_dropped_when_it_repeats_the_stop_name() -> None:
    same = search.BoardingStop("G1", "Kampung Melayu", 0, 0, "H1", "kampung  MELAYU")
    other = search.BoardingStop("G2", "Kampung Melayu", 0, 0, "H2", "Halte KM")
    alone = search.BoardingStop("G3", "Kampung Melayu", 0, 0, None, None)
    assert search.station_note(same) is None
    assert search.station_note(other) == "in Halte KM"
    assert search.station_note(alone) is None


def test_route_names_can_be_shortened() -> None:
    refs = [search.RouteRef(str(n), str(n), None) for n in range(1, 8)]
    assert search.route_names(refs, max_names=5) == "1, 2, 3, 4, 5 +2 more"
    assert search.route_names(refs[:5], max_names=5) == "1, 2, 3, 4, 5"


def test_same_name_stops_lists_all_members(stops) -> None:
    a2 = next(s for s in stops if s.stop_id == "A2")
    assert [s.stop_id for s in search.same_name_stops(stops, a2)] == ["A1", "A2"]


# --- Nearby stops ------------------------------------------------------------------


def test_nearby_stops_by_radius(stops, routes_by_stop) -> None:
    near_100 = search.nearby_stops(stops, routes_by_stop, -6.2000, 106.8000, 100)
    assert [(n.stop.stop_id, n.distance_m) for n in near_100] == [("A1", 0.0)]

    near_200 = search.nearby_stops(stops, routes_by_stop, -6.2000, 106.8000, 200)
    assert near_200[0].stop.stop_id == "A1"
    assert {n.stop.stop_id for n in near_200[1:]} == {"A2", "B1"}
    assert [n.distance_m for n in near_200[1:]] == pytest.approx([111.195, 111.195], abs=0.001)

    near_600 = search.nearby_stops(stops, routes_by_stop, -6.2000, 106.8000, 600)
    assert [n.stop.stop_id for n in near_600][-1] == "C1"
    assert near_600[-1].distance_m == pytest.approx(555.975, abs=0.001)
    assert "D1" not in {n.stop.stop_id for n in near_600}


def test_nearby_stops_list_their_routes(stops, routes_by_stop) -> None:
    near = search.nearby_stops(stops, routes_by_stop, -6.2010, 106.8000, 1)
    (b1,) = near
    # B1 is in R1:0:1, R1:1:1 (R1) and R2:na:1 (R2). R2 has no short name, so it
    # sorts first ("" < "1") and is shown by its route_id.
    assert search.route_names(b1.routes) == "R2, 1"


def test_centre_of_uses_the_median() -> None:
    def stop(lat: float, lon: float) -> search.BoardingStop:
        return search.BoardingStop("x", None, lat, lon, None, None)

    assert search.centre_of([stop(1, 10), stop(3, 30), stop(2, 20)]) == (2, 20)
    assert search.centre_of([stop(1, 10), stop(2, 20), stop(3, 30), stop(4, 40)]) == (2.5, 25)
    with pytest.raises(ValueError):
        search.centre_of([])


# --- Routes and patterns -------------------------------------------------------------


def test_patterns_serving_stop_and_readable_labels(conn) -> None:
    choices = search.patterns_serving_stop(conn, "A1")
    assert [c.pattern_id for c in choices] == ["R2:na:1", "R1:0:1", "R1:0:2"]
    # R1:0:1 and R1:0:2 share route and first/last stop, so each gets the
    # headsign of its only trip (T1, T4). R2:na:1 is unique: no extra detail.
    assert [c.headsign for c in choices] == [None, "Gamma via Beta", "Gamma via alpha"]
    assert search.pattern_labels(choices) == [
        "Beta <b>& → Alpha (2 stops)",
        'Alpha → Gamma (3 stops) · sign: "Gamma via Beta"',
        'Alpha → Gamma (3 stops) · sign: "Gamma via alpha"',
    ]


def _choice(pattern_id, route_id, direction_id, first, last, count, headsign=None):
    return search.PatternChoice(
        pattern_id, route_id, route_id, direction_id, first, last, count, headsign
    )


def test_pattern_label_normal_and_singular_stop() -> None:
    assert search.pattern_label(_choice("P", "9", 1, "X", "Y", 1)) == "X → Y (1 stop)"


def test_loop_labels_with_different_stop_counts() -> None:
    # Same shape as 7Q:0:1 / 7Q:0:2 in the real feed: both start and end at Blok M.
    plain = [_choice("7Q:0:1", "7Q", 0, "Blok M", "Blok M", 58),
             _choice("7Q:0:2", "7Q", 0, "Blok M", "Blok M", 68)]
    assert search.pattern_labels(plain) == [
        "Loop from Blok M (58 stops)",
        "Loop from Blok M (68 stops)",
    ]
    signed = [_choice("7Q:0:1", "7Q", 0, "Blok M", "Blok M", 58, "Kalibata dan Blok M"),
              _choice("7Q:0:2", "7Q", 0, "Blok M", "Blok M", 68, "Cawang Cililitan dan Blok M")]
    assert search.pattern_labels(signed) == [
        'Loop from Blok M (58 stops) · sign: "Kalibata dan Blok M"',
        'Loop from Blok M (68 stops) · sign: "Cawang Cililitan dan Blok M"',
    ]


def test_direction_added_only_when_labels_still_match() -> None:
    choices = [_choice("A:0:1", "A", 0, "X", "Y", 3), _choice("A:1:1", "A", 1, "X", "Y", 3)]
    assert search.pattern_labels(choices) == [
        "X → Y (3 stops) · direction 0",
        "X → Y (3 stops) · direction 1",
    ]
    # Same text on two different routes is not a clash: each row shows its route.
    other_routes = [_choice("A:0:1", "A", 0, "X", "Y", 3), _choice("B:0:1", "B", 0, "X", "Y", 3)]
    assert search.pattern_labels(other_routes) == ["X → Y (3 stops)", "X → Y (3 stops)"]


def test_pattern_id_added_as_last_resort() -> None:
    choices = [_choice("A:0:1", "A", 0, "X", "Y", 3), _choice("A:0:2", "A", 0, "X", "Y", 3)]
    assert search.pattern_labels(choices) == [
        "X → Y (3 stops) · direction 0 [A:0:1]",
        "X → Y (3 stops) · direction 0 [A:0:2]",
    ]


def test_pattern_stop_list_in_travel_order(conn) -> None:
    stops = search.pattern_stop_list(conn, "R1:1:1")
    assert [(s.position, s.stop_id) for s in stops] == [(1, "C1"), (2, "B1"), (3, "A2")]


def test_pattern_shape_sorted_by_sequence(conn) -> None:
    assert search.pattern_shape(conn, "R1:0:1") == [
        (-6.2000, 106.8000),
        (-6.2010, 106.8000),
        (-6.2050, 106.8000),
    ]


def test_pattern_without_shape_returns_empty(conn) -> None:
    assert search.pattern_shape(conn, "R1:1:1") == []


# --- Display helpers -----------------------------------------------------------------


def test_format_downloaded_at_in_jakarta_time() -> None:
    assert search.format_downloaded_at(DOWNLOADED_AT) == "2026-12-28 12:34 WIB"
    assert search.format_downloaded_at("2026-12-28T12:34:33.413330+07:00") == (
        "2026-12-28 12:34 WIB"
    )
    with pytest.raises(ValueError):
        search.format_downloaded_at("2026-12-28T12:34:33")


def test_validity_text() -> None:
    assert search.validity_text(None, None) == "Feed validity: not stated in the feed."
    assert search.validity_text("2026-01-01", None) == (
        "Feed validity: from 2026-01-01; end date not stated in the feed."
    )
    assert search.validity_text(None, "2026-12-31") == (
        "Feed validity: until 2026-12-31; start date not stated in the feed."
    )
    assert search.validity_text("2026-01-01", "2026-12-31") == (
        "Feed validity: 2026-01-01 to 2026-12-31."
    )


def test_nearby_summary() -> None:
    assert search.nearby_summary(22, 22, 500) == (
        "22 stops within 500 m (straight-line estimate)."
    )
    assert search.nearby_summary(1, 1, 100) == "1 stop within 100 m (straight-line estimate)."
    assert search.nearby_summary(80, 50, 800) == (
        "80 stops within 800 m (straight-line estimate). Showing the 50 nearest on the map."
    )


def test_view_bounds() -> None:
    # One degree of latitude is METRES_PER_DEGREE_LAT metres, so a half-width of
    # 0.001 of that is 0.001 degree. At latitude 60, cos = 0.5, so the longitude
    # half-width doubles to 0.002 degree.
    half = 0.001 * geo.METRES_PER_DEGREE_LAT
    (s, w), (n, e) = search.view_bounds(0.0, 100.0, half)
    assert (s, w, n, e) == pytest.approx((-0.001, 99.999, 0.001, 100.001))
    (s, w), (n, e) = search.view_bounds(60.0, 10.0, half)
    assert (s, w, n, e) == pytest.approx((59.999, 9.998, 60.001, 10.002))
    with pytest.raises(ValueError):
        search.view_bounds(0.0, 0.0, 0)


def test_popup_html_escapes_feed_text() -> None:
    assert search.popup_html("Beta <b>&", None) == "Beta &lt;b&gt;&amp;<br>(no name)"
    assert search.popup_html('a"b') == "a&quot;b"
    assert search.popup_html("A", small="<id>") == "A<br><small>&lt;id&gt;</small>"


def test_escaped_name_stays_text_in_rendered_folium_map() -> None:
    fmap = folium.Map(location=(-6.2, 106.8))
    text = search.popup_html("<script>x</script>")
    folium.Marker((-6.2, 106.8), popup=folium.Popup(text), tooltip=text).add_to(fmap)
    rendered = fmap.get_root().render()
    assert "<script>x</script>" not in rendered
    assert "&lt;script&gt;x&lt;/script&gt;" in rendered
