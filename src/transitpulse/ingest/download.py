"""Download the official Transjakarta GTFS Static archive.

This module performs a traceable, repeatable download of the GTFS ZIP from the
official source URL (see ``docs/DATA_SOURCES.md``). It records provenance
(timestamp, source URL, SHA-256), validates that the payload is a real ZIP
archive, and avoids saving duplicate content.

Design notes (T04):
- No new dependencies. Only the Python standard library is used
  (``urllib.request``, ``hashlib``, ``zipfile``, ``json``).
- Parsing the feed is out of scope here; that happens in T05/T06.
- The direct archive URL is not scraped from the live page. It must be copied
  from the official section H "Unduh" link and stored in
  ``transitpulse.config.GTFS_ARCHIVE_URL``.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import json
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
import zlib
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from transitpulse import config

# Read in 1 MiB blocks so a large archive is not held in memory twice.
_CHUNK_BYTES = 1024 * 1024

# Minimum signature of the ZIP local file header ("PK\x03\x04"). Used only as a
# fast pre-check; the authoritative validation is zipfile.is_zipfile/testzip.
_ZIP_MAGIC = b"PK\x03\x04"


class DownloadError(RuntimeError):
    """Raised when the download fails or the payload is not a valid ZIP."""


@dataclass(frozen=True)
class DownloadResult:
    """Outcome of a download attempt.

    Attributes:
        archive_path: Path to the stored archive, or None when the content
            duplicated an existing raw file and nothing new was written.
        sha256: Hex SHA-256 of the downloaded bytes.
        size_bytes: Size of the downloaded payload in bytes.
        source_url: URL the archive was requested from.
        final_url: URL actually served after any redirects (response.geturl()).
        downloaded_at: ISO timestamp (Asia/Jakarta) of the download.
        is_duplicate: True when an existing raw file already had this SHA-256.
    """

    archive_path: Path | None
    sha256: str
    size_bytes: int
    source_url: str
    final_url: str
    downloaded_at: str
    is_duplicate: bool


def _now_jakarta_iso() -> str:
    """Return the current time in Asia/Jakarta as an ISO-8601 string."""
    return datetime.now(ZoneInfo(config.APP_TIMEZONE)).isoformat()


def _fetch_bytes(url: str, timeout_s: float) -> tuple[bytes, str]:
    """Fetch the full response body for ``url``.

    Returns:
        A ``(payload, final_url)`` tuple, where ``final_url`` is the URL the
        response was actually served from after any redirects.

    Raises:
        DownloadError: on timeout, HTTP error, or any URL/connection error.
    """
    request = urllib.request.Request(
        url, headers={"User-Agent": "TransitPulse/0.1 (+student project)"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:  # noqa: S310
            final_url = response.geturl()
            buffer = io.BytesIO()
            while True:
                chunk = response.read(_CHUNK_BYTES)
                if not chunk:
                    break
                buffer.write(chunk)
            return buffer.getvalue(), final_url
    except urllib.error.HTTPError as exc:
        raise DownloadError(f"HTTP error {exc.code} while downloading {url}") from exc
    except urllib.error.URLError as exc:
        # URLError also covers socket timeouts raised inside urlopen.
        raise DownloadError(f"Network error while downloading {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise DownloadError(f"Timed out after {timeout_s}s while downloading {url}") from exc
    except http.client.HTTPException as exc:
        # e.g. a connection reset or malformed response mid-stream.
        raise DownloadError(f"Connection error while downloading {url}: {exc}") from exc
    except OSError as exc:
        # Socket-level errors (connection reset, broken pipe) surface as OSError.
        raise DownloadError(f"I/O error while downloading {url}: {exc}") from exc


def _looks_like_html(payload: bytes) -> bool:
    """Return True when the payload appears to be an HTML page, not a ZIP."""
    head = payload[:512].lstrip().lower()
    return head.startswith((b"<!doctype html", b"<html", b"<?xml"))


def _validate_zip(payload: bytes) -> None:
    """Validate that ``payload`` is a readable, non-corrupt ZIP archive.

    The content type header is intentionally ignored: a valid ZIP is accepted
    even if the server mislabels it. An HTML body is rejected early with a
    clear message; otherwise zipfile is the authoritative check.

    Raises:
        DownloadError: if the payload is HTML or not a valid ZIP.
    """
    if _looks_like_html(payload):
        raise DownloadError("Downloaded content looks like an HTML page, not a ZIP archive")
    if not payload.startswith(_ZIP_MAGIC) or not zipfile.is_zipfile(io.BytesIO(payload)):
        raise DownloadError("Downloaded content is not a valid ZIP archive")
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            bad_member = archive.testzip()
    except (zipfile.BadZipFile, zlib.error) as exc:
        raise DownloadError(f"Downloaded content is not a valid ZIP archive: {exc}") from exc
    if bad_member is not None:
        raise DownloadError(f"ZIP archive is corrupt; first bad entry: {bad_member}")


def _sha256(payload: bytes) -> str:
    """Return the hex SHA-256 digest of ``payload``."""
    digest = hashlib.sha256()
    digest.update(payload)
    return digest.hexdigest()


def _existing_sha256_match(dest_dir: Path, sha256: str) -> Path | None:
    """Return the path of an existing *.zip in ``dest_dir`` with this SHA-256.

    Returns None when no stored archive matches, so new content is saved.
    """
    for existing in sorted(dest_dir.glob("*.zip")):
        if _sha256(existing.read_bytes()) == sha256:
            return existing
    return None


def _timestamped_name(downloaded_at_iso: str) -> str:
    """Build a filesystem-safe timestamped archive filename."""
    stamp = downloaded_at_iso.replace(":", "").replace("-", "").replace(".", "_")
    return f"transjakarta_gtfs_{stamp}.zip"


def _write_atomic(dest_dir: Path, filename: str, payload: bytes) -> Path:
    """Write ``payload`` to ``dest_dir/filename`` atomically.

    The bytes are written to a temporary file in the same directory and then
    renamed into place, so an existing file is never left half-overwritten if
    the process is interrupted.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    final_path = dest_dir / filename
    fd, tmp_name = tempfile.mkstemp(dir=dest_dir, suffix=".part")
    tmp_path = Path(tmp_name)
    try:
        with open(fd, "wb") as handle:
            handle.write(payload)
        tmp_path.replace(final_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return final_path


def _write_metadata(archive_path: Path, result: DownloadResult) -> Path:
    """Write a JSON sidecar recording download provenance next to the archive."""
    meta_path = archive_path.with_suffix(archive_path.suffix + ".meta.json")
    payload = asdict(result)
    payload["archive_path"] = str(archive_path)
    meta_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return meta_path


def download_feed(
    url: str | None = None,
    dest_dir: Path | None = None,
    timeout_s: float = 60.0,
) -> DownloadResult:
    """Download the GTFS archive and store it with provenance metadata.

    Args:
        url: Direct archive URL. Defaults to ``config.GTFS_ARCHIVE_URL``.
        dest_dir: Directory to store the archive. Defaults to the configured
            raw-data directory.
        timeout_s: Socket timeout in seconds for the HTTP request.

    Returns:
        A DownloadResult describing the outcome. When the content duplicates an
        existing raw file, no new file is written and ``is_duplicate`` is True.

    Raises:
        DownloadError: on timeout, HTTP failure, HTML payload, or invalid ZIP.
        ValueError: when no URL is configured or provided.
    """
    source_url = url if url is not None else config.GTFS_ARCHIVE_URL
    if not source_url:
        raise ValueError(
            "No GTFS archive URL. Set config.GTFS_ARCHIVE_URL from the official "
            "PPID section H 'Unduh' link, or pass url=..."
        )
    if not source_url.lower().startswith("https://"):
        raise ValueError(f"GTFS archive URL must use https://, got: {source_url}")
    target_dir = dest_dir if dest_dir is not None else config.RAW_DATA_DIR

    payload, final_url = _fetch_bytes(source_url, timeout_s)
    if not final_url.lower().startswith("https://"):
        raise DownloadError(f"Archive was served over a non-https URL after redirects: {final_url}")
    _validate_zip(payload)
    sha256 = _sha256(payload)
    downloaded_at = _now_jakarta_iso()

    target_dir.mkdir(parents=True, exist_ok=True)
    duplicate = _existing_sha256_match(target_dir, sha256)
    if duplicate is not None:
        return DownloadResult(
            archive_path=duplicate,
            sha256=sha256,
            size_bytes=len(payload),
            source_url=source_url,
            final_url=final_url,
            downloaded_at=downloaded_at,
            is_duplicate=True,
        )

    archive_path = _write_atomic(target_dir, _timestamped_name(downloaded_at), payload)
    result = DownloadResult(
        archive_path=archive_path,
        sha256=sha256,
        size_bytes=len(payload),
        source_url=source_url,
        final_url=final_url,
        downloaded_at=downloaded_at,
        is_duplicate=False,
    )
    _write_metadata(archive_path, result)
    return result


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point: ``python -m transitpulse.ingest.download``."""
    parser = argparse.ArgumentParser(
        prog="python -m transitpulse.ingest.download",
        description="Download the official Transjakarta GTFS Static archive.",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="Direct archive URL (defaults to config.GTFS_ARCHIVE_URL).",
    )
    parser.add_argument(
        "--dest-dir",
        default=None,
        help="Directory to store the archive (defaults to data/raw).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="HTTP timeout in seconds (default: 60).",
    )
    args = parser.parse_args(argv)

    try:
        result = download_feed(
            url=args.url,
            dest_dir=Path(args.dest_dir) if args.dest_dir else None,
            timeout_s=args.timeout,
        )
    except (DownloadError, ValueError) as exc:
        print(f"Download failed: {exc}", file=sys.stderr)
        return 1

    if result.is_duplicate:
        print(
            f"Content already present (SHA-256 {result.sha256}); "
            f"kept existing file {result.archive_path}. No duplicate saved."
        )
    else:
        print(
            f"Downloaded {result.size_bytes} bytes to {result.archive_path}\n"
            f"SHA-256: {result.sha256}\n"
            f"Source:  {result.source_url}\n"
            f"At:      {result.downloaded_at}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
