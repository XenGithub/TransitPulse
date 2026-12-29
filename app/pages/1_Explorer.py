"""Explorer page (T12): stop search, routes at a stop, route shape, nearby stops.

This page only displays results. Lookups live in ``transitpulse.search``.
Scheduled GTFS data only; nothing shown here is live.

To keep the map light, it never draws all stops or all shapes. It draws only:
the selected stop and stops with the same name, one route pattern (its shape
and its stops), and at most ``MAP_MAX_STOPS`` nearby stops. The map opens
zoomed on about 500 m around the selected stop or tapped point.
"""

from __future__ import annotations

import re
from contextlib import closing
from pathlib import Path

import folium
import streamlit as st
from streamlit_folium import st_folium

from transitpulse import config, search

st.set_page_config(page_title="TransitPulse · Explorer", page_icon="🚌", layout="centered")

GTFS_NOTICE = (
    "GTFS Static Transjakarta © 2026 PT Transportasi Jakarta, "
    "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). "
    "Data processed by TransitPulse."
)
OSM_NOTICE = (
    "Map: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), "
    "Open Database License."
)
DISCLAIMER = (
    "Scheduled GTFS data, not live information. Distances are straight-line "
    "estimates, not walking routes. TransitPulse is an independent student project, "
    "not affiliated with PT Transportasi Jakarta."
)
MAP_HEIGHT_PX = 420

_MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|~<>])")


def md(text: str | None) -> str:
    """Escape Markdown characters so a feed name is shown as plain text."""
    return _MARKDOWN_SPECIAL.sub(r"\\\1", text or search.NO_NAME)


# --- Cached data (one copy per database file version) -------------------------


@st.cache_data(show_spinner=False)
def cached_stops(path: str, mtime: float) -> list[search.BoardingStop]:
    with closing(search.open_readonly(path)) as connection:
        return search.load_boarding_stops(connection)


@st.cache_data(show_spinner=False)
def cached_routes_by_stop(path: str, mtime: float) -> dict[str, tuple[search.RouteRef, ...]]:
    with closing(search.open_readonly(path)) as connection:
        return search.load_routes_by_stop(connection)


@st.cache_data(show_spinner=False)
def cached_feed_info(path: str, mtime: float) -> search.FeedInfo | None:
    with closing(search.open_readonly(path)) as connection:
        return search.feed_info(connection)


@st.cache_data(show_spinner=False)
def cached_patterns(path: str, mtime: float, stop_id: str) -> list[search.PatternChoice]:
    with closing(search.open_readonly(path)) as connection:
        return search.patterns_serving_stop(connection, stop_id)


@st.cache_data(show_spinner=False)
def cached_pattern_geometry(
    path: str, mtime: float, pattern_id: str
) -> tuple[list[search.PatternStop], list[tuple[float, float]]]:
    with closing(search.open_readonly(path)) as connection:
        return (
            search.pattern_stop_list(connection, pattern_id),
            search.pattern_shape(connection, pattern_id),
        )

# --- Page sections ------------------------------------------------------------

#: The map opens on a box this many metres around the selected stop (or the
#: tapped point). Users zoom out themselves to see a whole route.
MAP_VIEW_HALF_WIDTH_M = 500

ROUTE_COLOUR = "#1565c0"  # blue line and blue dots
NEARBY_COLOUR = "#e65100"  # orange squares
RADIUS_COLOUR = "#555555"  # dashed grey circle

LEGEND = (
    "Red pin: selected stop · numbered circles: stops with the same name · "
    "blue line with blue dots: chosen route and its stops · orange squares: "
    "nearby stops · dashed grey circle: nearby radius · black ✚: tapped point."
)


def render_footer(info: search.FeedInfo | None) -> None:
    st.divider()
    if info is None:
        st.caption("Feed download date: not recorded in this database.")
    else:
        st.caption(
            f"Feed downloaded {search.format_downloaded_at(info.downloaded_at)} "
            "from the official Transjakarta PPID page. "
            + search.validity_text(info.feed_start_date, info.feed_end_date)
        )
    st.caption(GTFS_NOTICE)
    st.caption(OSM_NOTICE)
    st.caption(DISCLAIMER)


def reset_centre_to_stop() -> None:
    st.session_state["centre_mode"] = "stop"


def main() -> None:
    st.title("Explorer")
    st.caption("Find a stop, see the routes that serve it, and look around it on the map.")

    db_path = search.database_path()
    if not db_path.is_file():
        st.error("The TransitPulse database was not found, so the Explorer cannot run.")
        st.caption(f"Expected file: {md(str(db_path))}. Build it with:")
        st.code("python -m transitpulse.ingest.build data/raw/<archive>.zip", language="bash")
        render_footer(None)
        st.stop()

    path, mtime = str(db_path), Path(db_path).stat().st_mtime
    stops = cached_stops(path, mtime)
    routes_by_stop = cached_routes_by_stop(path, mtime)
    info = cached_feed_info(path, mtime)
    by_id = {s.stop_id: s for s in stops}

    # 1. Stop search ---------------------------------------------------------------
    query = st.text_input("Search stop name", placeholder="e.g. Kampung Melayu")
    selected: search.BoardingStop | None = None
    if query.strip():
        matches = search.search_stops(stops, routes_by_stop, query)
        if not matches:
            st.info("No stop name contains that text. Try a shorter part of the name.")
        else:
            if len(matches) == config.SEARCH_RESULT_LIMIT:
                st.caption(
                    f"Showing the first {config.SEARCH_RESULT_LIMIT} matches. "
                    "Type more of the name to narrow the list."
                )
            labels = {m.stop.stop_id: search.stop_label(m) for m in matches}
            chosen = st.selectbox(
                "Matching stops", options=list(labels), format_func=labels.__getitem__
            )
            selected = by_id[chosen]

    # Reset the nearby centre when a different stop is picked.
    selected_id = selected.stop_id if selected else None
    if st.session_state.get("selected_stop_id") != selected_id:
        st.session_state["selected_stop_id"] = selected_id
        st.session_state["centre_mode"] = "stop"

    siblings: list[search.BoardingStop] = []
    pattern_stops: list[search.PatternStop] = []
    shape: list[tuple[float, float]] = []

    # 2. Routes serving the stop -----------------------------------------------------
    if selected:
        siblings = search.same_name_stops(stops, selected)
        if len(siblings) > 1:
            st.caption(
                f"{len(siblings)} stops share this name. The map numbers them "
                "like the (n/total) labels."
            )
        patterns = cached_patterns(path, mtime, selected.stop_id)
        st.subheader("Routes serving this stop")
        if not patterns:
            st.info("No route pattern in the feed stops here.")
        else:
            variants = search.pattern_labels(patterns)
            st.dataframe(
                [
                    {"Route": search.route_text(p), "Trip": variant}
                    for p, variant in zip(patterns, variants, strict=True)
                ],
                hide_index=True,
                width="stretch",
            )
            pattern_names = {
                p.pattern_id: f"{search.route_text(p)} · {variant}"
                for p, variant in zip(patterns, variants, strict=True)
            }
            pattern_id = st.selectbox(
                "Show on the map",
                options=list(pattern_names),
                format_func=pattern_names.__getitem__,
            )
            pattern_stops, shape = cached_pattern_geometry(path, mtime, pattern_id)
            if not shape:
                st.caption("No shape in the feed for this pattern; only its stops are drawn.")

    # 3. Nearby centre ----------------------------------------------------------------
    radius_m = st.slider(
        "Nearby radius (straight-line distance, metres)",
        min_value=config.NEARBY_RADIUS_MIN_M,
        max_value=config.NEARBY_RADIUS_MAX_M,
        value=config.NEARBY_RADIUS_M,
        step=50,
    )
    clicked = st.session_state.get("clicked_point")
    if st.session_state.get("centre_mode") == "click" and clicked:
        centre = clicked
    elif selected:
        centre = (selected.lat, selected.lon)
    else:
        centre = None

    nearby = search.nearby_stops(stops, routes_by_stop, *centre, radius_m) if centre else []

    # 4. Map ------------------------------------------------------------------------
    st.subheader("Map")
    fmap = build_map(
        stops, routes_by_stop, selected, siblings, pattern_stops, shape, centre, radius_m, nearby
    )
    result = st_folium(
        fmap,
        key="explorer_map",
        height=MAP_HEIGHT_PX,
        width=None,
        use_container_width=True,
        returned_objects=["last_clicked"],
    )
    last = (result or {}).get("last_clicked")
    if last:
        point = (float(last["lat"]), float(last["lng"]))
        if point != st.session_state.get("last_seen_click"):
            st.session_state["last_seen_click"] = point
            st.session_state["clicked_point"] = point
            st.session_state["centre_mode"] = "click"
            st.rerun()
    st.caption(LEGEND)

    # 5. Nearby stops ---------------------------------------------------------------
    st.subheader("Nearby stops")
    if centre is None:
        st.info("Search for a stop or tap the map to list nearby stops.")
    else:
        if st.session_state.get("centre_mode") == "click":
            st.markdown(
                f"Centre: **tapped map point** ({centre[0]:.5f}, {centre[1]:.5f}). "
                "The point is not saved."
            )
            if selected:
                st.button("Use the selected stop as centre", on_click=reset_centre_to_stop)
        else:
            st.markdown(f"Centre: **selected stop** {md(selected.stop_name)}")
        if not nearby:
            st.info(f"No stop found in this area (within {radius_m} m straight-line).")
        else:
            drawn = min(len(nearby), config.MAP_MAX_STOPS)
            st.caption(search.nearby_summary(len(nearby), drawn, radius_m))
            st.dataframe(
                [
                    {
                        "Stop": n.stop.stop_name or search.NO_NAME,
                        "Distance (m)": round(n.distance_m),
                        "Routes": search.route_names(n.routes) or "none",
                        "Stop ID": n.stop.stop_id,
                    }
                    for n in nearby
                ],
                hide_index=True,
                width="stretch",
            )
            st.caption(
                "Repeated stop names are separate stop IDs in the GTFS feed; "
                "their routes show which is which."
            )

    render_footer(info)


def _square_icon(colour: str) -> folium.DivIcon:
    return folium.DivIcon(
        icon_size=(14, 14),
        icon_anchor=(7, 7),
        html=(
            f'<div style="width:10px;height:10px;border:3px solid {colour};'
            'background:#fff"></div>'
        ),
    )


def build_map(
    stops: list[search.BoardingStop],
    routes_by_stop: dict[str, tuple[search.RouteRef, ...]],
    selected: search.BoardingStop | None,
    siblings: list[search.BoardingStop],
    pattern_stops: list[search.PatternStop],
    shape: list[tuple[float, float]],
    centre: tuple[float, float] | None,
    radius_m: int,
    nearby: list[search.NearbyStop],
) -> folium.Map:
    """A Folium map with only the layers listed in the module docstring.

    The view opens on ``MAP_VIEW_HALF_WIDTH_M`` around the centre (tapped point
    or selected stop); with neither, on the median of all stops. Every name
    placed in a popup or tooltip goes through ``search.popup_html``.
    """
    focus = centre or ((selected.lat, selected.lon) if selected else None)
    fmap = folium.Map(location=focus or search.centre_of(stops), zoom_start=16 if focus else 11)

    # Route: blue line, blue dots for its stops.
    if shape:
        folium.PolyLine(shape, color=ROUTE_COLOUR, weight=5, opacity=0.85).add_to(fmap)
    for ps in pattern_stops:
        folium.CircleMarker(
            (ps.lat, ps.lon),
            radius=4,
            color="#ffffff",
            weight=1,
            fill=True,
            fill_color=ROUTE_COLOUR,
            fill_opacity=1,
            tooltip=search.popup_html(
                f"{ps.position}. {ps.stop_name or search.NO_NAME}", small=ps.stop_id
            ),
        ).add_to(fmap)

    # Nearby: dashed grey radius circle, orange squares.
    if centre:
        folium.Circle(
            centre, radius=radius_m, color=RADIUS_COLOUR, weight=2, fill=False, dash_array="6"
        ).add_to(fmap)
        for n in nearby[: config.MAP_MAX_STOPS]:
            folium.Marker(
                (n.stop.lat, n.stop.lon),
                icon=_square_icon(NEARBY_COLOUR),
                tooltip=search.popup_html(
                    n.stop.stop_name,
                    f"{round(n.distance_m)} m · Routes: {search.route_names(n.routes) or 'none'}",
                    small=n.stop.stop_id,
                ),
            ).add_to(fmap)

    if len(siblings) > 1:
        for number, stop in enumerate(siblings, start=1):
            note = search.station_note(stop)
            folium.Marker(
                (stop.lat, stop.lon),
                icon=folium.DivIcon(
                    icon_size=(22, 22),
                    icon_anchor=(11, 11),
                    html=(
                        '<div style="background:#fff;border:2px solid #000;border-radius:50%;'
                        'width:18px;height:18px;text-align:center;'
                        f'font:bold 12px/18px sans-serif;color:#000">{number}</div>'
                    ),
                ),
                popup=folium.Popup(
                    search.popup_html(
                        f"{stop.stop_name or search.NO_NAME} ({number}/{len(siblings)})",
                        *([note] if note else []),
                        "Routes: "
                        + (search.route_names(routes_by_stop.get(stop.stop_id, ())) or "none"),
                        small=stop.stop_id,
                    )
                ),
            ).add_to(fmap)
    if selected:
        folium.Marker(
            (selected.lat, selected.lon),
            icon=folium.Icon(color="red"),
            popup=folium.Popup(
                search.popup_html(selected.stop_name, "Selected stop", small=selected.stop_id)
            ),
        ).add_to(fmap)

    # Tapped point: high-contrast cross drawn above every other marker.
    if centre and st.session_state.get("centre_mode") == "click":
        folium.Marker(
            centre,
            icon=folium.DivIcon(
                icon_size=(28, 28),
                icon_anchor=(14, 14),
                html=(
                    '<div style="font:bold 28px/28px sans-serif;color:#000;'
                    "text-shadow:-2px 0 #fff,2px 0 #fff,0 -2px #fff,0 2px #fff\">✚</div>"
                ),
            ),
            tooltip="Tapped point (not saved)",
            z_index_offset=1000,
        ).add_to(fmap)

    if focus:
        fmap.fit_bounds(search.view_bounds(*focus, MAP_VIEW_HALF_WIDTH_M))
    return fmap


main()
