# Technical steering

This file points to the authoritative documents rather than duplicating them.
For the full, binding rules see `AGENTS.md`.

## Approved stack
Python 3.12 · pandas · SQLite (built-in `sqlite3`) · Streamlit · Folium ·
streamlit-folium · pytest · Ruff. Do not add a new dependency without
explaining the need and obtaining owner approval (`AGENTS.md`).

## Key conventions (see `AGENTS.md` for the complete list)
- Core modules under `src/transitpulse/` must not import Streamlit; UI lives
  under `app/`.
- Store time as integer seconds and money as integer rupiah; keep GTFS
  identifiers as text; preserve service times greater than `24:00:00`.
- Application timezone is `Asia/Jakarta`.

## Common commands
    pip install -e ".[dev]"   # editable install with dev tools
    pytest                    # run tests
    ruff check .              # lint

## Routing, fares, and data assumptions
See `docs/ALGORITHM_DESIGN.md`, `docs/DATA_SOURCES.md`, and
`docs/DATA_DICTIONARY.md`.
