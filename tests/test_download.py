"""Offline tests for the GTFS download module (T04).

All network access is mocked. No test touches the real PPID source. Expected
SHA-256 values are computed here from the fixture bytes with hashlib, never
copied from the module under test.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import os
import urllib.error
import zipfile
from pathlib import Path

import pytest

from transitpulse.ingest import download


def _make_zip_bytes(entries: dict[str, bytes] | None = None) -> bytes:
    """Build an in-memory valid ZIP archive and return its raw bytes."""
    if entries is None:
        entries = {"agency.txt": b"agency_id,agency_name\n1,Transjakarta\n"}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _corrupt_zip_bytes() -> bytes:
    """Return bytes that start like a ZIP but are not a valid archive."""
    return download._ZIP_MAGIC + b"this is not really a zip body"


def _zip_with_damaged_entry() -> bytes:
    """Build a structurally valid ZIP, then corrupt only one entry's data.

    The central directory stays intact, so is_zipfile() accepts the archive and
    the entry can still be listed; the damage is confined to the compressed
    data region and is caught only by testzip()/BadZipFile during extraction.
    """
    # Incompressible content so there is a real compressed body to damage.
    payload = bytearray(_make_zip_bytes({"stops.txt": os.urandom(4096)}))

    with zipfile.ZipFile(io.BytesIO(bytes(payload))) as archive:
        info = archive.getinfo("stops.txt")
    # Local file header is 30 bytes, then the filename and extra field.
    start = info.header_offset + 30 + len(info.filename) + len(info.extra)
    end = start + info.compress_size
    assert end <= len(payload)
    for offset in range(start, end):
        payload[offset] ^= 0xFF
    return bytes(payload)


class _FakeResponse:
    """Minimal context-manager stand-in for urlopen's return value."""

    def __init__(self, payload: bytes, final_url: str) -> None:
        self._stream = io.BytesIO(payload)
        self._final_url = final_url

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc: object) -> None:
        self._stream.close()

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    def geturl(self) -> str:
        return self._final_url


_DEFAULT_URL = "https://example.test/gtfs.zip"


@pytest.fixture
def patch_urlopen(monkeypatch: pytest.MonkeyPatch):
    """Return a helper that makes urlopen return given bytes or raise an error.

    ``final_url`` controls what the fake response's geturl() reports, so a test
    can simulate a redirect to a different (e.g. non-https) location.
    """

    def _apply(
        payload: bytes | None = None,
        error: Exception | None = None,
        final_url: str = _DEFAULT_URL,
    ):
        def fake_urlopen(request, timeout=None):  # noqa: ANN001, ARG001
            if error is not None:
                raise error
            return _FakeResponse(payload if payload is not None else b"", final_url)

        monkeypatch.setattr(download.urllib.request, "urlopen", fake_urlopen)

    return _apply


def test_successful_download_records_provenance(tmp_path: Path, patch_urlopen) -> None:
    payload = _make_zip_bytes()
    expected_sha = hashlib.sha256(payload).hexdigest()
    patch_urlopen(payload=payload)

    result = download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert result.is_duplicate is False
    assert result.sha256 == expected_sha
    assert result.size_bytes == len(payload)
    assert result.source_url == "https://example.test/gtfs.zip"
    assert result.archive_path is not None
    assert result.archive_path.exists()
    assert result.archive_path.read_bytes() == payload

    meta_path = result.archive_path.with_suffix(result.archive_path.suffix + ".meta.json")
    assert meta_path.exists()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["sha256"] == expected_sha
    assert meta["source_url"] == "https://example.test/gtfs.zip"
    assert meta["archive_path"] == str(result.archive_path)


def test_final_url_from_geturl_is_recorded(tmp_path: Path, patch_urlopen) -> None:
    payload = _make_zip_bytes()
    redirected = "https://cdn.example.test/gtfs/latest.zip"
    patch_urlopen(payload=payload, final_url=redirected)

    result = download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert result.final_url == redirected
    assert result.archive_path is not None
    meta_path = result.archive_path.with_suffix(result.archive_path.suffix + ".meta.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["final_url"] == redirected


def test_non_https_final_url_is_rejected(tmp_path: Path, patch_urlopen) -> None:
    # The request URL is https, but a redirect lands on http: reject it.
    patch_urlopen(payload=_make_zip_bytes(), final_url="http://insecure.example.test/gtfs.zip")

    with pytest.raises(download.DownloadError, match="non-https URL"):
        download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_timeout_leaves_no_partial_file(tmp_path: Path, patch_urlopen) -> None:
    patch_urlopen(error=TimeoutError("timed out"))

    with pytest.raises(download.DownloadError, match="Timed out"):
        download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_http_error_raises_clear_message(tmp_path: Path, patch_urlopen) -> None:
    http_error = urllib.error.HTTPError(
        url="https://example.test/gtfs.zip", code=404, msg="Not Found", hdrs=None, fp=None
    )
    patch_urlopen(error=http_error)

    with pytest.raises(download.DownloadError, match="HTTP error 404"):
        download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_url_error_raises_clear_message(tmp_path: Path, patch_urlopen) -> None:
    patch_urlopen(error=urllib.error.URLError("name resolution failed"))

    with pytest.raises(download.DownloadError, match="Network error"):
        download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_html_payload_is_rejected(tmp_path: Path, patch_urlopen) -> None:
    patch_urlopen(payload=b"<!DOCTYPE html>\n<html><body>Not a feed</body></html>")

    with pytest.raises(download.DownloadError, match="HTML page"):
        download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_corrupt_zip_is_rejected(tmp_path: Path, patch_urlopen) -> None:
    patch_urlopen(payload=_corrupt_zip_bytes())

    with pytest.raises(download.DownloadError, match="not a valid ZIP archive"):
        download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_valid_zip_accepted_regardless_of_content_type(tmp_path: Path, patch_urlopen) -> None:
    # The module does not inspect Content-Type; a valid ZIP body is enough.
    payload = _make_zip_bytes({"stops.txt": b"stop_id,stop_name\nS1,Blok M\n"})
    patch_urlopen(payload=payload)

    result = download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert result.archive_path is not None
    assert result.archive_path.exists()


def test_duplicate_content_is_not_saved_twice(tmp_path: Path, patch_urlopen) -> None:
    payload = _make_zip_bytes()
    expected_sha = hashlib.sha256(payload).hexdigest()
    patch_urlopen(payload=payload)

    first = download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)
    assert first.is_duplicate is False
    assert first.archive_path is not None

    second = download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)
    assert second.is_duplicate is True
    assert second.sha256 == expected_sha
    assert second.archive_path == first.archive_path

    # Only one archive on disk (plus its single metadata sidecar).
    archives = sorted(tmp_path.glob("*.zip"))
    assert archives == [first.archive_path]


def test_new_content_gets_a_distinct_timestamped_file(tmp_path: Path, patch_urlopen) -> None:
    payload_a = _make_zip_bytes({"agency.txt": b"a,b\n1,one\n"})
    patch_urlopen(payload=payload_a)
    first = download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    payload_b = _make_zip_bytes({"agency.txt": b"a,b\n2,two\n"})
    patch_urlopen(payload=payload_b)
    second = download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert first.archive_path is not None
    assert second.archive_path is not None
    assert first.archive_path != second.archive_path
    assert first.sha256 != second.sha256
    assert len(sorted(tmp_path.glob("*.zip"))) == 2


def test_missing_url_raises_value_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(download.config, "GTFS_ARCHIVE_URL", None)

    with pytest.raises(ValueError, match="No GTFS archive URL"):
        download.download_feed(url=None, dest_dir=tmp_path)


def test_default_dest_dir_uses_raw_data_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, patch_urlopen
) -> None:
    raw_dir = tmp_path / "raw"
    monkeypatch.setattr(download.config, "RAW_DATA_DIR", raw_dir)
    payload = _make_zip_bytes()
    patch_urlopen(payload=payload)

    result = download.download_feed(url="https://example.test/gtfs.zip")

    assert result.archive_path is not None
    assert result.archive_path.parent == raw_dir
    assert result.archive_path.exists()


def test_connection_reset_becomes_download_error(tmp_path: Path, patch_urlopen) -> None:
    patch_urlopen(error=ConnectionResetError("connection reset by peer"))

    with pytest.raises(download.DownloadError, match="I/O error"):
        download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_http_exception_becomes_download_error(tmp_path: Path, patch_urlopen) -> None:
    patch_urlopen(error=http.client.IncompleteRead(b"partial"))

    with pytest.raises(download.DownloadError, match="Connection error"):
        download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_damaged_compressed_entry_is_rejected(tmp_path: Path, patch_urlopen) -> None:
    damaged = _zip_with_damaged_entry()
    # Guard: the central directory must still be readable, otherwise this test
    # would pass for the wrong reason (magic/is_zipfile rejection, not testzip).
    with zipfile.ZipFile(io.BytesIO(damaged)) as archive:
        assert "stops.txt" in archive.namelist()
    patch_urlopen(payload=damaged)

    with pytest.raises(download.DownloadError, match="not a valid ZIP archive|corrupt"):
        download.download_feed(url="https://example.test/gtfs.zip", dest_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_non_https_url_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="must use https"):
        download.download_feed(url="http://example.test/gtfs.zip", dest_dir=tmp_path)
