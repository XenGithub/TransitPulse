"""Smoke tests for the T03 skeleton.

A smoke test checks only that the project is installed and importable and that
the most basic invariants hold. It does not test any feature behavior.
"""

import transitpulse
from transitpulse import config


def test_package_imports() -> None:
    """The package can be imported and exposes a version string."""
    assert isinstance(transitpulse.__version__, str)
    assert transitpulse.__version__


def test_app_timezone_is_jakarta() -> None:
    """The application timezone constant is Jakarta local time (AGENTS.md)."""
    assert config.APP_TIMEZONE == "Asia/Jakarta"
