"""Offline tests for GTFS validation (T06).

The valid fixture lives in ``tests/fixtures/broken_gtfs/valid/``. Each broken
variant folder holds only the file(s) it replaces; ``make_feed`` copies the
valid feed to a temporary folder and overlays one variant. Expected counts are
hand-calculated from the fixture rows (see the comment above each test), never
copied from the program output.
"""

from __future__ import annotations

import hashlib
import shutil
import zipfile
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from transitpulse.validate import report
from transitpulse.validate.checks import (
    CHECK_IDS,
    CheckResult,
    FeedLoadError,
    load_feed,
    parse_gtfs_date,
    parse_gtfs_time,
    run_checks,
)

FIXTURES = Path(__file__).parent / "fixtures" / "broken_gtfs"
VALID = FIXTURES / "valid"
CATEGORIES_VALID = FIXTURES / "service_categories_valid.csv"
CATEGORIES_BROKEN = FIXTURES / "service_categories_broken.csv"


def make_feed(
    tmp_path: Path,
    variant: str | None = None,
    remove: tuple[str, ...] = (),
    extra: dict[str, bytes] | None = None,
) -> Path:
    """Copy the valid feed, overlay a variant, remove or add files."""
    target = tmp_path / "feed"
    shutil.copytree(VALID, target)
    if variant is not None:
        for item in (FIXTURES / variant).iterdir():
            shutil.copy(item, target / item.name)
    for name in remove:
        (target / name).unlink()
    for name, data in (extra or {}).items():
        (target / name).write_bytes(data)
    return target


def results_for(
    feed_dir: Path, categories: Path | None = CATEGORIES_VALID
) -> dict[str, CheckResult]:
    return {r.check_id: r for r in run_checks(load_feed(feed_dir), categories)}


def assert_fail(result: CheckResult, count: int) -> None:
    assert result.status == "fail", result
    assert result.count == count, result.examples


# --- Parsers ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "seconds"),
    [
        ("00:00:00", 0),
        ("8:05:00", 29_100),  # 8*3600 + 5*60
        ("24:05:00", 86_700),  # 24*3600 + 5*60: after midnight, still valid
        ("25:00:00", 90_000),
    ],
)
def test_parse_gtfs_time_valid(value: str, seconds: int) -> None:
    assert parse_gtfs_time(value) == seconds


@pytest.mark.parametrize("value", ["", "08:60:00", "08:00", "-1:00:00", "08:00:00 "])
def test_parse_gtfs_time_invalid(value: str) -> None:
    assert parse_gtfs_time(value) is None


def test_parse_gtfs_date() -> None:
    assert parse_gtfs_date("20040115") == date(2004, 1, 15)
    assert parse_gtfs_date("20261301") is None
    assert parse_gtfs_date("2026-01-01") is None


# --- Loading keeps values unchanged -----------------------------------------


def test_load_feed_keeps_text_and_empty_values(tmp_path: Path) -> None:
    feed = load_feed(make_feed(tmp_path))
    routes = feed.tables["routes.txt"]
    assert list(routes["route_short_name"]) == ["01", "02"]  # leading zero kept
    stop_times = feed.tables["stop_times.txt"]
    assert stop_times.loc[4, "arrival_time"] == ""  # empty stays empty, not NaN


def test_load_feed_rejects_non_archive(tmp_path: Path) -> None:
    bogus = tmp_path / "not_a_zip.zip"
    bogus.write_text("<html>not a zip</html>")
    with pytest.raises(FeedLoadError):
        load_feed(bogus)


# --- Passing case for every check -----------------------------------------


def test_run_checks_returns_every_check_in_order(tmp_path: Path) -> None:
    ids = [r.check_id for r in run_checks(load_feed(make_feed(tmp_path)), CATEGORIES_VALID)]
    assert ids == list(CHECK_IDS)


@pytest.mark.parametrize("check_id", CHECK_IDS)
def test_valid_fixture_passes_every_check(tmp_path: Path, check_id: str) -> None:
    result = results_for(make_feed(tmp_path))[check_id]
    assert result.status == "pass", result


def test_valid_fixture_exit_code_zero(tmp_path: Path) -> None:
    assert report.exit_code(run_checks(load_feed(make_feed(tmp_path)), CATEGORIES_VALID)) == 0


# --- Failing case for every check -----------------------------------------


def test_archive_readable_fails_on_non_utf8(tmp_path: Path) -> None:
    # stops.txt holds byte 0xE9 (Latin-1 "é"), which is not valid UTF-8: 1 file.
    feed = make_feed(tmp_path, extra={"stops.txt": b"stop_id,stop_name\nS1,Caf\xe9\n"})
    assert_fail(results_for(feed)["archive_readable"], 1)


def test_required_files_fails_without_stop_times(tmp_path: Path) -> None:
    assert_fail(results_for(make_feed(tmp_path, remove=("stop_times.txt",)))["required_files"], 1)


def test_required_files_fails_without_any_calendar(tmp_path: Path) -> None:
    assert_fail(results_for(make_feed(tmp_path, remove=("calendar.txt",)))["required_files"], 1)


def test_required_files_accepts_calendar_dates_only(tmp_path: Path) -> None:
    results = results_for(make_feed(tmp_path, "dates_only", remove=("calendar.txt",)))
    assert results["required_files"].status == "pass"
    assert results["foreign_keys"].status == "pass"  # WK found in calendar_dates.txt
    assert results["service_coverage"].status == "pass"  # exception_type 1 adds a day


def test_optional_and_extra_files_do_not_fail(tmp_path: Path) -> None:
    feed = make_feed(
        tmp_path,
        remove=("frequencies.txt", "transfers.txt"),
        extra={"vendor_extra.txt": b"a,b\n1,2\n"},
    )
    results = run_checks(load_feed(feed), CATEGORIES_VALID)
    by_id = {r.check_id: r for r in results}
    assert by_id["required_files"].status == "pass"
    assert "vendor_extra.txt" in by_id["required_files"].note
    assert by_id["frequency_windows"].status == "not_applicable"
    assert by_id["exact_times_values"].status == "not_applicable"
    assert by_id["transfer_types"].status == "not_applicable"
    assert report.exit_code(results) == 0


def test_unreadable_extra_file_does_not_fail(tmp_path: Path) -> None:
    feed = make_feed(tmp_path, extra={"vendor_extra.txt": b"a\n\xe9\n"})
    result = results_for(feed)["archive_readable"]
    assert result.status == "pass"
    assert "vendor_extra.txt" in result.note


@pytest.mark.parametrize("bad_row", [0, 1])
def test_extra_non_empty_fields_are_reported(tmp_path: Path, bad_row: int) -> None:
    # One of two routes has a fifth value under a four-column header: 1 row.
    rows = ["R1,TJ,01,3", "R2,TJ,02,3"]
    rows[bad_row] += ",EXTRA"
    text = "route_id,agency_id,route_short_name,route_type\n" + "\n".join(rows) + "\n"
    feed_dir = make_feed(tmp_path, extra={"routes.txt": text.encode()})
    results = run_checks(load_feed(feed_dir), CATEGORIES_VALID)
    result = {r.check_id: r for r in results}["archive_readable"]
    assert_fail(result, 1)
    assert f"routes.txt line {bad_row + 2}:" in result.examples[0]
    assert "EXTRA" in result.examples[0]
    assert report.exit_code(results) == 1
    assert list(load_feed(feed_dir).tables["routes.txt"]["route_id"]) == ["R1", "R2"]


def test_trailing_comma_on_every_row_keeps_columns(tmp_path: Path) -> None:
    text = b"route_id,agency_id,route_short_name,route_type\nR1,TJ,01,3,\nR2,TJ,02,3,\n"
    feed_dir = make_feed(tmp_path, extra={"routes.txt": text})
    routes = load_feed(feed_dir).tables["routes.txt"]
    assert list(routes["route_id"]) == ["R1", "R2"]
    assert list(routes["route_type"]) == ["3", "3"]
    assert {r.status for r in results_for(feed_dir).values()} == {"pass"}


def test_row_with_too_few_fields_gives_empty_values(tmp_path: Path) -> None:
    # R2 stops after agency_id: route_type (a required value) is empty: 1.
    text = b"route_id,agency_id,route_short_name,route_type\nR1,TJ,01,3\nR2,TJ\n"
    feed_dir = make_feed(tmp_path, extra={"routes.txt": text})
    routes = load_feed(feed_dir).tables["routes.txt"]
    assert list(routes["route_short_name"]) == ["01", ""]
    results = results_for(feed_dir)
    assert results["archive_readable"].status == "pass"
    assert_fail(results["required_values"], 1)


def test_required_columns_fails(tmp_path: Path) -> None:
    # trips.txt header lacks service_id: 1 missing column.
    assert_fail(results_for(make_feed(tmp_path, "missing_column"))["required_columns"], 1)


def test_primary_keys_fails_on_duplicate_stop(tmp_path: Path) -> None:
    # S2 appears twice in stops.txt: 1 extra row.
    assert_fail(results_for(make_feed(tmp_path, "duplicate_ids"))["primary_keys_unique"], 1)


def test_required_values_fails_on_empty_route_id(tmp_path: Path) -> None:
    # trips.txt line 3 has an empty route_id: 1 problem.
    assert_fail(results_for(make_feed(tmp_path, "empty_required"))["required_values"], 1)


def test_foreign_keys_fails_on_unknown_stop(tmp_path: Path) -> None:
    # stop_times.txt line 3 points to S9, which is not in stops.txt: 1 problem.
    assert_fail(results_for(make_feed(tmp_path, "bad_references"))["foreign_keys"], 1)


def test_stop_sequence_fails_on_repeat_and_non_integer(tmp_path: Path) -> None:
    # T1 uses stop_sequence 2 twice (1) and T2 has stop_sequence "2a" (1): 2.
    assert_fail(results_for(make_feed(tmp_path, "duplicate_sequence"))["stop_sequence_unique"], 2)


def test_time_format_fails(tmp_path: Path) -> None:
    # Line 3: arrival "8:61:00" (minute 61) and departure "08:11" (no seconds): 2.
    assert_fail(results_for(make_feed(tmp_path, "bad_time_format"))["stop_times_time_format"], 2)


def test_time_format_counts_times_after_midnight_as_valid(tmp_path: Path) -> None:
    result = results_for(make_feed(tmp_path))["stop_times_time_format"]
    assert result.status == "pass"
    assert result.note.startswith("2 time value(s)")  # T2: 24:05:00 arrival + departure


def test_trip_endpoint_times_fails(tmp_path: Path) -> None:
    # T1 last stop (stop_sequence 3) has an empty arrival_time: 1 problem.
    result = results_for(make_feed(tmp_path, "missing_endpoint_time"))["trip_endpoint_times"]
    assert_fail(result, 1)


def test_stop_times_not_backwards_fails(tmp_path: Path) -> None:
    # T1 line 3: departure 08:09 < arrival 08:10. Line 4: arrival 08:05 < 08:09.
    # Two rows flagged.
    result = results_for(make_feed(tmp_path, "times_backwards"))["stop_times_not_backwards"]
    assert_fail(result, 2)


def test_frequency_windows_fails(tmp_path: Path) -> None:
    # Row 1 headway_secs 0; row 2 end 21:00 is not after start 22:00: 2.
    assert_fail(results_for(make_feed(tmp_path, "bad_frequencies"))["frequency_windows"], 2)


def test_exact_times_fails(tmp_path: Path) -> None:
    # Row 2 exact_times = 2: 1 problem.
    assert_fail(results_for(make_feed(tmp_path, "bad_exact_times"))["exact_times_values"], 1)


def test_transfer_types_fails(tmp_path: Path) -> None:
    # Row 1 transfer_type 7; row 2 min_transfer_time -5: 2 problems.
    assert_fail(results_for(make_feed(tmp_path, "bad_transfers"))["transfer_types"], 2)


def test_calendar_values_fails_on_calendar(tmp_path: Path) -> None:
    # monday = 2 (1) and end_date 20260101 before start_date 20271231 (1): 2.
    assert_fail(results_for(make_feed(tmp_path, "bad_calendar"))["calendar_values"], 2)


def test_calendar_values_fails_on_calendar_dates(tmp_path: Path) -> None:
    # Row 1 exception_type 3 (1); row 2 date "2027-01-06" is not YYYYMMDD (1): 2.
    assert_fail(results_for(make_feed(tmp_path, "bad_calendar_dates"))["calendar_values"], 2)


def test_calendar_date_plausibility_warns_on_2004(tmp_path: Path) -> None:
    # start_date 20040115 is before the provisional 20150101 threshold: 1.
    feed = make_feed(tmp_path, "old_calendar")
    results = run_checks(load_feed(feed), CATEGORIES_VALID)
    result = {r.check_id: r for r in results}["calendar_date_plausibility"]
    assert_fail(result, 1)
    assert result.severity == "warning"
    assert report.exit_code(results) == 0  # a warning never changes the exit code


def test_service_coverage_fails_without_active_day(tmp_path: Path) -> None:
    # WK has all seven day flags 0 and no calendar_dates.txt: 1 service.
    result = results_for(make_feed(tmp_path, "no_active_days"))["service_coverage"]
    assert_fail(result, 1)
    assert "calendar_dates.txt is absent" in result.note


def test_coordinates_valid_fails(tmp_path: Path) -> None:
    # ST lat 95 (out of range), S2 empty lat, S3 lon "abc", S4 lat "nan": 4.
    # EN is location_type 3, so its empty coordinates are allowed.
    results = results_for(make_feed(tmp_path, "bad_coordinates"))
    assert_fail(results["coordinates_valid"], 4)
    assert results["coordinates_valid"].severity == "critical"


def test_coordinates_outside_box_is_a_warning(tmp_path: Path) -> None:
    # S3 lon 110.0 is valid but outside the provisional 106.3..107.3 box: 1.
    feed = make_feed(tmp_path, "outside_box")
    results = run_checks(load_feed(feed), CATEGORIES_VALID)
    by_id = {r.check_id: r for r in results}
    assert_fail(by_id["coordinates_in_provisional_box"], 1)
    assert by_id["coordinates_in_provisional_box"].severity == "warning"
    assert by_id["coordinates_valid"].status == "pass"
    assert report.exit_code(results) == 0


def test_service_categories_fails(tmp_path: Path) -> None:
    # R1 "brt" not allowed (1); R9 mikrotrans without evidence (1); R9 not in
    # routes.txt (1); R2 has no row (1): 4 problems.
    results = results_for(make_feed(tmp_path), categories=CATEGORIES_BROKEN)
    assert_fail(results["service_categories"], 4)


def test_service_categories_not_applicable_without_file(tmp_path: Path) -> None:
    assert results_for(make_feed(tmp_path), categories=None)["service_categories"].status == (
        "not_applicable"
    )


# --- Exit code and report ---------------------------------------------------


def test_critical_failure_gives_non_zero_exit(tmp_path: Path) -> None:
    results = run_checks(load_feed(make_feed(tmp_path, "times_backwards")), CATEGORIES_VALID)
    assert report.exit_code(results) == 1


def test_render_markdown_lists_every_check(tmp_path: Path) -> None:
    feed = load_feed(make_feed(tmp_path, "bad_transfers"))
    results = run_checks(feed, CATEGORIES_VALID)
    text = report.render_markdown(
        feed,
        results,
        generated_at=datetime(2026, 12, 28, 12, 0, tzinfo=ZoneInfo("Asia/Jakarta")),
        sha256=None,
    )
    assert "| Check ID | Status | Severity | Count | Description | Examples |" in text
    for check_id in CHECK_IDS:
        assert f"| {check_id} |" in text
    assert "| transfer_types | fail | critical | 2 |" in text
    assert "- Exit code: 1" in text


def _zip_folder(folder: Path, target: Path) -> Path:
    with zipfile.ZipFile(target, "w") as archive:
        for item in sorted(folder.iterdir()):
            archive.write(item, item.name)
    return target


def test_main_writes_report_and_leaves_archive_unchanged(tmp_path: Path) -> None:
    archive = _zip_folder(make_feed(tmp_path), tmp_path / "feed.zip")
    before = hashlib.sha256(archive.read_bytes()).hexdigest()
    output = tmp_path / "out" / "quality_report.md"
    code = report.main(
        [str(archive), "--output", str(output), "--categories", str(CATEGORIES_VALID)]
    )
    assert code == 0
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == before
    text = output.read_text(encoding="utf-8")
    assert f"- SHA-256: `{before}`" in text
    assert "| archive_readable | pass | critical | 0 |" in text


def test_main_returns_one_on_critical_failure(tmp_path: Path) -> None:
    output = tmp_path / "quality_report.md"
    feed = make_feed(tmp_path, "bad_frequencies")
    assert report.main([str(feed), "--output", str(output)]) == 1
    assert output.is_file()


def test_main_returns_one_when_feed_unreadable(tmp_path: Path) -> None:
    missing = tmp_path / "missing.zip"
    assert report.main([str(missing), "--output", str(tmp_path / "r.md")]) == 1
