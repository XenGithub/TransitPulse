"""Build the SQLite database from a validated GTFS archive (T07).

Usage (from the repository root)::

    python -m transitpulse.ingest.build data/raw/<archive>.zip

Steps, in order. Any failure stops the build and leaves the previous
database untouched:

1. Read ``<archive>.meta.json`` (written by T04) and check that the archive's
   SHA-256 matches the recorded value.
2. Read the feed with the T06 loader and run the T06 checks. A *critical*
   failure stops the build before any database file is written. Warnings are
   printed but do not stop it.
3. Write every table to a temporary file next to the final database
   (``transitpulse.tmp.sqlite``) in one transaction.
4. Run ``PRAGMA integrity_check`` and ``PRAGMA foreign_key_check``, then
   compare the row count of every table with its source file.
5. Close the connection, then ``os.replace`` the temporary file onto the
   final path. On one filesystem this rename is atomic: readers see either the
   old database or the new one, never half of one.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from transitpulse import config, db
from transitpulse.ingest import load, patterns, walk_links
from transitpulse.validate.checks import Feed, FeedLoadError, load_feed, run_checks
from transitpulse.validate.report import critical_failures, file_sha256

DEFAULT_CATEGORIES = config.REFERENCE_DATA_DIR / "service_categories.csv"
META_KEYS = ("downloaded_at", "source_url", "sha256")


class BuildError(Exception):
    """Raised when the database cannot be built safely."""


@dataclass(frozen=True)
class BuildResult:
    """Source row-count checks plus what the derived (T08) steps produced."""

    counts: list[load.CountCheck]
    walk_links: walk_links.WalkLinkSummary
    patterns: patterns.PatternSummary


def meta_path_for(archive: Path) -> Path:
    """The T04 metadata file that sits next to ``archive``."""
    return archive.with_name(archive.name + ".meta.json")


def temp_path_for(output: Path) -> Path:
    """Temporary database path, e.g. ``transitpulse.tmp.sqlite``."""
    return output.with_name(f"{output.stem}.tmp{output.suffix}")


def read_meta(path: Path) -> dict[str, str]:
    """Read the download metadata and check that the needed keys exist."""
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BuildError(f"cannot read metadata {path}: {exc}") from exc
    missing = [key for key in META_KEYS if not meta.get(key)]
    if missing:
        raise BuildError(f"metadata {path} is missing {', '.join(missing)}")
    return meta


def verify_sha256(archive: Path, meta: Mapping[str, str]) -> str:
    """Return the archive hash, or fail if it differs from the metadata."""
    if not archive.is_file():
        raise BuildError(f"archive not found: {archive}")
    actual = file_sha256(archive)
    if actual != meta["sha256"]:
        raise BuildError(
            f"SHA-256 mismatch for {archive.name}: file {actual}, metadata {meta['sha256']}"
        )
    return actual


def _write_database(
    temp: Path,
    feed: Feed,
    meta: Mapping[str, str],
    categories: Mapping[str, tuple[str, str | None]],
    radius_m: float,
) -> BuildResult:
    """Create and fill the temporary database; the connection is always closed."""
    connection = db.connect(temp)
    try:
        db.create_schema(connection)
        with connection:  # one transaction: commit on success, rollback on error
            expected = load.load_tables(connection, feed, meta, categories)
            walk_summary = walk_links.build_walk_links(connection, radius_m)
            pattern_summary = patterns.build_patterns(connection)
        (integrity,) = connection.execute("PRAGMA integrity_check").fetchone()
        if integrity != "ok":
            raise BuildError(f"integrity_check failed: {integrity}")
        broken = connection.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise BuildError(f"foreign_key_check found {len(broken)} broken references")
        counts = load.reconcile_counts(connection, expected)
    finally:
        connection.close()
    differences = [c for c in counts if not c.matches]
    if differences:
        detail = "; ".join(
            f"{c.table}: source {c.source_rows}, loaded {c.loaded_rows}" for c in differences
        )
        raise BuildError(f"row counts differ: {detail}")
    return BuildResult(counts, walk_summary, pattern_summary)


def build_database(
    archive: Path,
    output: Path = config.DATABASE_PATH,
    categories_path: Path = DEFAULT_CATEGORIES,
) -> list[load.CountCheck]:
    """Build ``output`` from ``archive`` and return the row-count checks."""
    return build_database_with_details(archive, output, categories_path).counts


def build_database_with_details(
    archive: Path,
    output: Path = config.DATABASE_PATH,
    categories_path: Path = DEFAULT_CATEGORIES,
    radius_m: float = config.TRANSFER_RADIUS_M,
) -> BuildResult:
    """Build ``output`` from ``archive``; also return the derived-table summaries."""
    archive, output = Path(archive), Path(output)
    meta = read_meta(meta_path_for(archive))
    verify_sha256(archive, meta)
    if not Path(categories_path).is_file():
        raise BuildError(f"category file not found: {categories_path}")
    try:
        feed = load_feed(archive)
    except (FeedLoadError, OSError) as exc:
        raise BuildError(f"cannot read feed: {exc}") from exc
    results = run_checks(feed, categories_path)
    critical = critical_failures(results)
    if critical:
        names = ", ".join(r.check_id for r in critical)
        raise BuildError(f"critical validation failures, database not built: {names}")
    categories = load.read_categories(Path(categories_path))

    output.parent.mkdir(parents=True, exist_ok=True)
    temp = temp_path_for(output)
    temp.unlink(missing_ok=True)  # leftover from an earlier crashed build
    try:
        result = _write_database(temp, feed, meta, categories, radius_m)
    except (
        load.LoadError,
        walk_links.WalkLinkError,
        patterns.PatternError,
        sqlite3.Error,
    ) as exc:
        temp.unlink(missing_ok=True)
        raise BuildError(f"database not built: {exc}") from exc
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    os.replace(temp, output)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the TransitPulse SQLite database.")
    parser.add_argument("archive", type=Path, help="GTFS ZIP archive downloaded by T04")
    parser.add_argument("--output", type=Path, default=config.DATABASE_PATH)
    parser.add_argument("--categories", type=Path, default=DEFAULT_CATEGORIES)
    args = parser.parse_args(argv)
    try:
        result = build_database_with_details(args.archive, args.output, args.categories)
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"{'table':<16} {'source':>8} {'loaded':>8}")
    for c in result.counts:
        print(f"{c.table:<16} {c.source_rows:>8} {c.loaded_rows:>8}")
    print(f"\nwalk links (radius {config.TRANSFER_RADIUS_M} m, straight-line estimate):")
    for name, value in vars(result.walk_links).items():
        print(f"  {name:<28} {value:>8}")
    print("\nroute patterns (grouped by route, direction and stop order):")
    for name, value in vars(result.patterns).items():
        print(f"  {name:<28} {value:>8}")
    print(f"database: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
