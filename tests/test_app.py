"""Offline tests for the Streamlit pages (T12, Explorer part).

``streamlit.testing.v1.AppTest`` runs a page script without a browser. The
database is the hand-made one from ``test_search.build_test_db``, selected via
the ``TRANSITPULSE_DB`` environment variable. The map itself (a browser
component) is not rendered here; phone-width layout is checked by hand.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from test_search import build_test_db
from transitpulse import config

APP_DIR = Path(__file__).resolve().parents[1] / "app"
EXPLORER = APP_DIR / "pages" / "1_Explorer.py"
HOME = APP_DIR / "Home.py"


def all_text(at: AppTest) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption]
    parts += [e.value for e in at.info] + [e.value for e in at.error]
    return "\n".join(str(p) for p in parts)


@pytest.fixture()
def explorer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.setenv(config.DATABASE_ENV_VAR, str(build_test_db(tmp_path / "app.sqlite")))
    at = AppTest.from_file(str(EXPLORER), default_timeout=30)
    at.run()
    return at


def test_home_page_runs_and_says_planner_is_not_ready() -> None:
    at = AppTest.from_file(str(HOME), default_timeout=30)
    at.run()
    assert not at.exception
    assert "Planner is not implemented yet" in all_text(at)


def test_missing_database_shows_error_and_attribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(config.DATABASE_ENV_VAR, str(tmp_path / "missing.sqlite"))
    at = AppTest.from_file(str(EXPLORER), default_timeout=30)
    at.run()
    assert not at.exception
    text = all_text(at)
    assert "database was not found" in text
    assert "PT Transportasi Jakarta" in text
    assert "OpenStreetMap contributors" in text


def test_footer_shows_feed_date_and_attribution(explorer: AppTest) -> None:
    assert not explorer.exception
    text = all_text(explorer)
    assert "Feed downloaded 2026-12-28 12:34 WIB" in text
    assert "Feed validity: not stated in the feed." in text
    assert "not stated in the feed to" not in text
    assert "GTFS Static Transjakarta © 2026 PT Transportasi Jakarta" in text
    assert "OpenStreetMap contributors" in text
    assert "not live information" in text


def test_radius_slider_defaults_to_500(explorer: AppTest) -> None:
    (slider,) = explorer.slider
    assert slider.value == 500
    assert (slider.min, slider.max) == (100, 800)
    assert "straight-line" in slider.label


def test_no_match_state(explorer: AppTest) -> None:
    explorer.text_input[0].input("zzz").run()
    assert "No stop name contains that text" in all_text(explorer)


def test_search_select_stop_and_pattern(explorer: AppTest) -> None:
    explorer.text_input[0].input("alpha").run()
    assert not explorer.exception
    stop_box, pattern_box = explorer.selectbox
    assert stop_box.options == [
        "Alpha (1/2) · in Halte Alpha · Routes: R2, 1 · A1",
        "alpha (2/2) · in Halte Alpha · Routes: 1 · A2",
    ]
    assert pattern_box.options == [
        "R2 · Beta <b>& → Alpha (2 stops)",
        '1 · Alpha → Gamma (3 stops) · sign: "Gamma via Beta"',
        '1 · Alpha → Gamma (3 stops) · sign: "Gamma via alpha"',
    ]
    routes_table, nearby_table = explorer.dataframe
    assert list(routes_table.value.columns) == ["Route", "Trip"]
    assert list(nearby_table.value.columns) == ["Stop", "Distance (m)", "Routes", "Stop ID"]
    # Around A1 within 500 m: A1 (0 m), A2 and B1 (111.195 m). C1 is 555.975 m away.
    assert list(nearby_table.value["Stop ID"]) == ["A1", "A2", "B1"]
    text = all_text(explorer)
    assert "2 stops share this name" in text
    assert "Centre: **selected stop** Alpha" in text
    assert "3 stops within 500 m (straight-line estimate)." in text
    assert "Showing the" not in text
    assert "Repeated stop names are separate stop IDs in the GTFS feed" in text


def test_tapped_point_centre_and_back_to_stop(explorer: AppTest) -> None:
    explorer.text_input[0].input("alpha").run()
    # Simulate what the page stores after a map tap (the map component itself
    # does not run in AppTest).
    explorer.session_state["clicked_point"] = (-6.2050, 106.8000)
    explorer.session_state["centre_mode"] = "click"
    explorer.run()
    assert "Centre: **tapped map point** (-6.20500, 106.80000)" in all_text(explorer)

    (button,) = explorer.button
    button.click().run()
    assert "Centre: **selected stop** Alpha" in all_text(explorer)
