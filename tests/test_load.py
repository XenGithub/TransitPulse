"""Offline tests for the SQLite build (T07).

The fixture ``tests/fixtures/mini_gtfs/`` is a tiny hand-written feed. Each
test zips its ``.txt`` files into a temporary folder and writes a matching
``.meta.json`` (as T04 would). ``service_categories.csv`` in the same folder is
the category reference; it is not put in the ZIP.

Every expected value below is hand-calculated from the fixture rows, never
copied from program output.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import zipfile
from pathlib import Path

import pytest

from transitpulse import db
from transitpulse.ingest import build, load

MINI = Path(__file__).parent / "fixtures" / "mini_gtfs"
CATEGORIES = MINI / "service_categories.csv"
SOURCE_URL = "https://example.com/gtfs"
DERIVED_TABLES = ("walk_links", "route_patterns", "pattern_stops", "pattern_trips")

# Hand-counted data rows (header excluded) in each fixture file.
EXPECTED_COUNTS = {
    "feed_versions": 1,
    "agency": 1,
    "stops": 4,
    "routes": 2,
    "trips": 3,
    "stop_times": 7,
    "calendar": 2,
    "calendar_dates": 2,
    "frequencies": 2,
    "transfers": 3,
    "shapes": 3,
}

# Column lists copied by hand from docs/DATA_DICTIONARY.md.
DICTIONARY_COLUMNS = {
    "feed_versions": [
        "id", "downloaded_at", "source_url", "sha256", "feed_start_date", "feed_end_date",
    ],
    "agency": [
        "agency_id", "agency_name", "agency_url", "agency_timezone", "agency_lang",
        "agency_phone", "agency_fare_url",
    ],
    "stops": [
        "stop_id", "stop_name", "stop_lat", "stop_lon", "location_type", "parent_station",
        "stop_code", "wheelchair_boarding",
    ],
    "routes": [
        "route_id", "agency_id", "route_short_name", "route_long_name", "route_desc",
        "route_type", "route_color", "route_text_color", "service_category",
        "classification_evidence",
    ],
    "trips": [
        "trip_id", "route_id", "service_id", "trip_headsign", "direction_id", "block_id",
        "shape_id",
    ],
    "stop_times": [
        "trip_id", "stop_sequence", "stop_id", "arrival_s", "departure_s", "timepoint",
        "pickup_type", "drop_off_type",
    ],
    "calendar": [
        "service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
        "sunday", "start_date", "end_date",
    ],
    "calendar_dates": ["service_id", "service_date", "exception_type"],
    "frequencies": ["trip_id", "start_s", "end_s", "headway_s", "exact_times"],
    "transfers": [
        "transfer_row_id", "from_stop_id", "to_stop_id", "from_route_id", "to_route_id",
        "from_trip_id", "to_trip_id", "transfer_type", "min_transfer_time",
    ],
    "shapes": [
        "shape_id", "shape_pt_lat", "shape_pt_lon", "shape_pt_sequence", "shape_dist_traveled",
    ],
}


# --- Helpers ----------------------------------------------------------------


def make_archive(
    tmp_path: Path,
    remove: tuple[str, ...] = (),
    replace: dict[str, str] | None = None,
) -> Path:
    """Zip the mini feed (with optional changes) and write its metadata."""
    files = {p.name: p.read_text(encoding="utf-8") for p in sorted(MINI.glob("*.txt"))}
    for name in remove:
        del files[name]
    files.update(replace or {})
    archive = tmp_path / "feed.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        for name, text in files.items():
            handle.writestr(name, text)
    meta = {
        "downloaded_at": "2026-12-28T12:00:00+07:00",
        "source_url": SOURCE_URL,
        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
    }
    build.meta_path_for(archive).write_text(json.dumps(meta), encoding="utf-8")
    return archive


def build_ok(tmp_path: Path, **changes: object) -> Path:
    archive = make_archive(tmp_path, **changes)  # type: ignore[arg-type]
    output = tmp_path / "out" / "transitpulse.sqlite"
    build.build_database(archive, output, CATEGORIES)
    return output


def query(path: Path, sql: str, params: tuple = ()) -> list[tuple]:
    connection = sqlite3.connect(path)
    try:
        return connection.execute(sql, params).fetchall()
    finally:
        connection.close()


@pytest.fixture
def built(tmp_path: Path) -> Path:
    return build_ok(tmp_path)


# --- Schema and counts ------------------------------------------------------


def test_schema_matches_data_dictionary(built: Path) -> None:
    connection = sqlite3.connect(built)
    try:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        # Derived T08 tables are checked in tests/test_walk_links.py.
        assert tables - set(DERIVED_TABLES) == set(DICTIONARY_COLUMNS)
        for table, columns in DICTIONARY_COLUMNS.items():
            assert db.table_columns(connection, table) == columns
    finally:
        connection.close()


def test_extra_source_columns_are_not_stored(built: Path) -> None:
    # stops.txt has platform_code; trips.txt has wheelchair_accessible.
    assert "platform_code" not in DICTIONARY_COLUMNS["stops"]
    columns = [row[1] for row in query(built, "PRAGMA table_info(trips)")]
    assert "wheelchair_accessible" not in columns


def test_row_counts_match_hand_counts(tmp_path: Path) -> None:
    archive = make_archive(tmp_path)
    counts = build.build_database(archive, tmp_path / "db.sqlite", CATEGORIES)
    assert {c.table: c.source_rows for c in counts} == EXPECTED_COUNTS
    assert {c.table: c.loaded_rows for c in counts} == EXPECTED_COUNTS
    for table, expected in EXPECTED_COUNTS.items():
        assert query(tmp_path / "db.sqlite", f"SELECT COUNT(*) FROM {table}") == [(expected,)]


# --- Values -----------------------------------------------------------------


def test_text_ids_keep_leading_zeros(built: Path) -> None:
    assert query(built, "SELECT stop_id, typeof(stop_id) FROM stops WHERE stop_id='007'") == [
        ("007", "text")
    ]
    assert query(built, "SELECT route_id FROM routes ORDER BY route_id") == [("01",), ("02",)]


def test_times_after_midnight_are_preserved(built: Path) -> None:
    # 24:50:00 = 24*3600 + 50*60 = 89400; 25:10:00 = 25*3600 + 10*60 = 90600.
    rows = query(
        built,
        "SELECT stop_sequence, arrival_s, departure_s FROM stop_times "
        "WHERE trip_id='T2' ORDER BY stop_sequence",
    )
    assert rows == [(1, 89400, 89400), (2, 90600, 90600)]
    # 23:30:00 = 84600; 25:00:00 = 90000; 06:00:00 = 21600; 09:00:00 = 32400.
    rows = query(built, "SELECT start_s, end_s, headway_s, exact_times FROM frequencies "
                        "ORDER BY start_s")
    assert rows == [(21600, 32400, 600, 0), (84600, 90000, 900, None)]


def test_empty_source_values_become_null(built: Path) -> None:
    assert query(
        built,
        "SELECT arrival_s, departure_s, timepoint FROM stop_times "
        "WHERE trip_id='T3' AND stop_sequence=5",
    ) == [(None, None, 0)]
    assert query(built, "SELECT location_type FROM stops WHERE stop_id='009'") == [(None,)]
    assert query(built, "SELECT route_desc, route_color FROM routes WHERE route_id='02'") == [
        (None, None)
    ]
    assert query(built, "SELECT shape_dist_traveled FROM shapes WHERE shape_pt_sequence=2") == [
        (None,)
    ]


def test_transfers_keep_all_six_identifiers(built: Path) -> None:
    rows = query(built, "SELECT * FROM transfers ORDER BY transfer_row_id")
    assert rows == [
        (1, "007", "008", None, None, None, None, 2, 120),
        (2, "008", "008", "01", "02", None, None, 0, None),
        (3, "007", "007", None, None, "T1", "T3", 3, None),
    ]


def test_dates_are_iso(built: Path) -> None:
    assert query(built, "SELECT start_date, end_date FROM calendar WHERE service_id='WD'") == [
        ("2026-01-01", "2026-12-31")
    ]
    assert query(built, "SELECT service_id, service_date, exception_type FROM calendar_dates "
                        "ORDER BY service_id") == [("WD", "2026-08-17", 2), ("WE", "2026-08-17", 1)]


def test_feed_version_row(tmp_path: Path) -> None:
    output = build_ok(tmp_path)
    archive_hash = hashlib.sha256((tmp_path / "feed.zip").read_bytes()).hexdigest()
    assert query(output, "SELECT * FROM feed_versions") == [
        (1, "2026-12-28T12:00:00+07:00", SOURCE_URL, archive_hash, None, None)
    ]


def test_feed_info_dates_when_present(tmp_path: Path) -> None:
    feed_info = (
        "feed_publisher_name,feed_publisher_url,feed_lang,feed_start_date,feed_end_date\n"
        "Test,https://example.com,id,20260101,20261231\n"
    )
    output = build_ok(tmp_path, replace={"feed_info.txt": feed_info})
    assert query(output, "SELECT feed_start_date, feed_end_date FROM feed_versions") == [
        ("2026-01-01", "2026-12-31")
    ]


def test_service_category_comes_from_reference_csv(built: Path) -> None:
    assert query(built, "SELECT route_id, service_category, classification_evidence "
                        "FROM routes ORDER BY route_id") == [
        ("01", "transjakarta", "route_desc='BRT'"),
        ("02", "unknown", None),
    ]


def test_converters_reject_bad_values() -> None:
    assert load.to_text("") is None
    assert load.to_text("007") == "007"
    assert load.to_int("") is None
    assert load.to_seconds("24:05:00") == 86700  # 24*3600 + 5*60
    assert load.to_iso_date("20260817") == "2026-08-17"
    for convert, bad in [
        (load.to_int, "x"),
        (load.to_real, "north"),
        (load.to_seconds, "8am"),
        (load.to_iso_date, "2026-08-17"),
    ]:
        with pytest.raises(load.LoadError):
            convert(bad)


# --- Safety gates -----------------------------------------------------------


def test_critical_failure_builds_nothing(tmp_path: Path) -> None:
    archive = make_archive(tmp_path, remove=("trips.txt",))  # required_files is critical
    output = tmp_path / "out" / "transitpulse.sqlite"
    with pytest.raises(build.BuildError, match="critical"):
        build.build_database(archive, output, CATEGORIES)
    assert not output.exists()
    assert not build.temp_path_for(output).exists()


def test_failed_build_keeps_previous_database(tmp_path: Path) -> None:
    output = build_ok(tmp_path)
    before = output.read_bytes()
    bad = tmp_path / "bad"
    bad.mkdir()
    archive = make_archive(bad, remove=("trips.txt",))
    with pytest.raises(build.BuildError):
        build.build_database(archive, output, CATEGORIES)
    assert output.read_bytes() == before


def test_error_while_writing_keeps_previous_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = build_ok(tmp_path)
    before = output.read_bytes()

    def broken_rows(*args: object) -> list:
        raise load.LoadError("simulated failure")

    monkeypatch.setattr(load, "table_rows", broken_rows)
    with pytest.raises(build.BuildError, match="simulated failure"):
        build.build_database(tmp_path / "feed.zip", output, CATEGORIES)
    assert output.read_bytes() == before
    assert not build.temp_path_for(output).exists()


def test_sha256_mismatch_fails(tmp_path: Path) -> None:
    archive = make_archive(tmp_path)
    meta_path = build.meta_path_for(archive)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["sha256"] = "0" * 64
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    output = tmp_path / "db.sqlite"
    with pytest.raises(build.BuildError, match="SHA-256 mismatch"):
        build.build_database(archive, output, CATEGORIES)
    assert not output.exists()


def test_missing_metadata_fails(tmp_path: Path) -> None:
    archive = make_archive(tmp_path)
    build.meta_path_for(archive).unlink()
    with pytest.raises(build.BuildError, match="metadata"):
        build.build_database(archive, tmp_path / "db.sqlite", CATEGORIES)


def test_row_count_difference_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real_rows = load.table_rows

    def drop_one_stop_time(feed, spec, categories):  # type: ignore[no-untyped-def]
        rows = real_rows(feed, spec, categories)
        return rows[:-1] if spec.table == "stop_times" else rows

    monkeypatch.setattr(load, "table_rows", drop_one_stop_time)
    archive = make_archive(tmp_path)
    output = tmp_path / "db.sqlite"
    with pytest.raises(build.BuildError, match="stop_times: source 7, loaded 6"):
        build.build_database(archive, output, CATEGORIES)
    assert not output.exists()
    assert not build.temp_path_for(output).exists()


def test_reconcile_counts_reports_each_table() -> None:
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE TABLE a (x)")
        connection.executemany("INSERT INTO a VALUES (?)", [(1,), (2,)])
        checks = load.reconcile_counts(connection, {"a": 3})
    finally:
        connection.close()
    assert [(c.table, c.source_rows, c.loaded_rows, c.matches) for c in checks] == [
        ("a", 3, 2, False)
    ]


def test_connections_closed_before_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[sqlite3.Connection] = []
    real_connect, real_replace = db.connect, os.replace

    def recording_connect(path):  # type: ignore[no-untyped-def]
        connection = real_connect(path)
        opened.append(connection)
        return connection

    def checking_replace(src, dst):  # type: ignore[no-untyped-def]
        assert opened, "build opened no connection"
        for connection in opened:
            with pytest.raises(sqlite3.ProgrammingError):  # closed connection
                connection.execute("SELECT 1")
        real_replace(src, dst)

    monkeypatch.setattr(db, "connect", recording_connect)
    monkeypatch.setattr(build.os, "replace", checking_replace)
    build_ok(tmp_path)


def test_rebuild_replaces_database_and_leaves_no_temp(tmp_path: Path) -> None:
    output = build_ok(tmp_path)
    build.build_database(tmp_path / "feed.zip", output, CATEGORIES)
    assert query(output, "SELECT COUNT(*) FROM feed_versions") == [(1,)]
    assert not build.temp_path_for(output).exists()
    assert build.temp_path_for(output).name == "transitpulse.tmp.sqlite"


def test_main_prints_counts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    archive = make_archive(tmp_path)
    output = tmp_path / "db.sqlite"
    code = build.main([str(archive), "--output", str(output), "--categories", str(CATEGORIES)])
    assert code == 0
    printed = capsys.readouterr().out
    assert "stop_times" in printed and "7" in printed
