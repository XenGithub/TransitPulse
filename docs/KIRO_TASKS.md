# Kiro Implementation Tasks

Follow `AGENTS.md` and `docs/DEVELOPMENT_ROADMAP.md`. One task per branch. For each task: read the source-of-truth documents, propose a plan, wait for owner approval, implement only the approved scope, run tests, and provide the required handoff report.

## Standard task workflow
1. Read `AGENTS.md` and this file.
2. Read the task's relevant PRD, architecture, data dictionary, and algorithm sections.
3. State the task ID, assumptions, files to be changed, dependencies, test plan, and risks.
4. Wait for explicit owner approval before writing files.
5. Implement only that task. Ask before expanding scope.
6. Run required tests and report actual output.
7. Explain the change in Indonesian for the owner.

## T03 — Repository skeleton
- **Read:** `AGENTS.md`, `README.md`, `docs/ARCHITECTURE.md`.
- **Files:** `pyproject.toml`, `.gitignore`, `ATTRIBUTION.md`, `.kiro/steering/{product,tech,structure}.md`, `src/transitpulse/{__init__,config}.py`, `app/Home.py`, `tests/test_smoke.py`, required package `__init__.py` files.
- **Do not:** download GTFS or implement routing.
- **Acceptance:** editable install, smoke test, Ruff check; ignored data folders; steering files reference rather than duplicate the source-of-truth docs.

## T04 — Official feed download
- **Read:** `docs/DATA_SOURCES.md`, `docs/DEVELOPMENT_ROADMAP.md` T04.
- **Files:** `src/transitpulse/ingest/download.py`, `tests/test_download.py`.
- **Dependencies:** T02 confirmation of the official download action; T03.
- **Do not:** parse the feed or use unofficial endpoints.
- **Acceptance:** timestamp, source URL, SHA-256; timeout/error/non-ZIP/repeat-download behaviour; offline mocked tests.

## T05 — First-look GTFS EDA
- **Read:** `docs/DATA_SOURCES.md`, `docs/DATA_DICTIONARY.md`, current GTFS Schedule Reference.
- **Files:** `notebooks/01_first_look.ipynb`, `data/reference/service_categories.csv`, `docs/research/gtfs_inspection.md`, reviewed edits to data-source/dictionary docs only with owner approval.
- **Dependencies:** T04.
- **Do not:** silently clean source data or guess route categories.
- **Acceptance:** documented inventory of tables, columns, row counts, missing data, calendars, frequencies, transfer types, times, coordinates, and classification evidence.

## T06 — GTFS validation and quality report
- **Read:** `docs/DATA_DICTIONARY.md`, `docs/DATA_SOURCES.md`, EDA report.
- **Files:** `src/transitpulse/validate/{checks,report}.py`, `tests/test_validate.py`, `tests/fixtures/broken_gtfs/`.
- **Dependencies:** T04, T05.
- **Do not:** mutate the raw archive or quietly coerce invalid values.
- **Acceptance:** explicit pass/fail/not-applicable per check; critical failures use a non-zero exit; malformed fixtures test each major rule.

## T07 — SQLite database build
- **Read:** `docs/ARCHITECTURE.md`, `docs/DATA_DICTIONARY.md`.
- **Files:** `src/transitpulse/db.py`, `src/transitpulse/ingest/{build,load}.py`, `tests/test_load.py`.
- **Dependencies:** T06.
- **Do not:** discard nullable source fields needed later by routing or audit.
- **Acceptance:** schema matches approved dictionary; text IDs and >24:00 times preserved; atomic replacement; fixture tests run offline.

## T08 — Geographic utilities and walking links
- **Read:** `docs/ALGORITHM_DESIGN.md` sections 6 and 4; `docs/DATA_DICTIONARY.md`.
- **Files:** `src/transitpulse/geo.py`, `src/transitpulse/ingest/walk_links.py`, `src/transitpulse/ingest/patterns.py`, `tests/test_geo.py`, `tests/test_walk_links.py`, `tests/test_patterns.py`; owner-approved edits to `src/transitpulse/{db,config}.py`, `src/transitpulse/ingest/build.py`, `docs/DATA_DICTIONARY.md`.
- **Dependencies:** T07.
- **Scope note (owner decision, 2026-12-28):** `route_patterns` and `pattern_stops` had no owning task, so they are built in T08, together with `pattern_trips` (trip-to-pattern link). Trips are grouped by route, direction, and ordered stop list only; running times are not assumed equal and stay in `stop_times`.
- **Do not:** label straight-line estimates as actual pedestrian paths or bypass forbidden transfers.
- **Acceptance:** hand-checked Haversine tests, radius boundary tests, no self-links, explicit transfer rules take precedence and apply per direction; every trip with stop times belongs to exactly one pattern.

## T09 — Time-dependent routing
- **Read:** `docs/ALGORITHM_DESIGN.md`, `docs/PRD.md`, transfer/frequency/service-day fields in `docs/DATA_DICTIONARY.md`.
- **Files:** `src/transitpulse/routing/{graph,dijkstra,journeys}.py`, `tests/test_routing.py`, `tests/fixtures/toy_gtfs/`.
- **Dependencies:** T01, T05, T07, T08; C06 review recommended.
- **Do not:** implement static average wait for fixed scheduled trips, require `frequencies.txt` for every trip, or silently ignore unsupported transfer types.
- **Acceptance:** hand-calculated tests for direct service, next-departure logic, transfers, frequency service, prohibited transfer, inactive service, after midnight, and no route. Explain the search state to the owner before full-network use.

## T10 — Date-aware fare estimation
- **Read:** `docs/DATA_SOURCES.md`, `docs/ALGORITHM_DESIGN.md` section 10, `data/reference/fare_rules.csv` after T02.
- **Files:** `src/transitpulse/fares.py`, `tests/test_fares.py`, approved fare reference CSV.
- **Dependencies:** T02, T05, T07.
- **Do not:** hard-code amounts, infer categories without evidence, or apply cross-mode integrated fare to the Transjakarta-only MVP.
- **Acceptance:** date boundaries, 3-hour policy, service combinations, unknown categories, and legal verification status have explicit tests. Unresolved rules return unknown.

## T11 — Ranking and explanations
- **Read:** `docs/PRD.md` ranking requirements and `docs/ALGORITHM_DESIGN.md` sections 7–11.
- **Files:** `src/transitpulse/ranking.py`, `src/transitpulse/explain.py`, `tests/test_ranking.py`, `tests/test_explain.py`.
- **Dependencies:** T09, T10.
- **Do not:** describe the heuristic candidate set as exhaustive or “globally best”.
- **Acceptance:** all four preferences, candidate deduplication, dominance, 15-minute boundary, unknown-fare behaviour, ties, and one-candidate explanations are tested.

## T12 — Explorer and Planner UI
- **Read:** `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/ALGORITHM_DESIGN.md`.
- **Files:** `app/Home.py`, `app/pages/{1_Explorer,2_Planner}.py`, `src/transitpulse/search.py`, `tests/test_search.py`, `tests/test_app.py`.
- **Dependencies:** T07, T08 for Explorer; T11 for Planner.
- **Do not:** claim live data, crowd levels, or unsupported modes.
- **Acceptance:** usable pages, source/feed date, estimate disclaimers, unknown-fare state, phone-width checks, and tests.

## T13 — Evaluation
- **Read:** `docs/PRD.md` success targets and `docs/ALGORITHM_DESIGN.md` evaluation section.
- **Files:** `notebooks/02_evaluation.ipynb`, `data/reference/od_pairs.csv`, `docs/EVALUATION.md`, `docs/LIMITATIONS.md`.
- **Dependencies:** T11, T12.
- **Do not:** invent reference outcomes or omit failed cases.
- **Acceptance:** reproducible metrics, sample sizes, failure analysis, sensitivity analysis, user-test findings with anonymisation.

## T14 — Release
- **Read:** all docs, especially `AGENTS.md`, `DATA_SOURCES.md`, and `LIMITATIONS.md`.
- **Files:** `README.md`, `docs/LIMITATIONS.md`, `docs/images/`, deployment configuration, owner-approved release docs.
- **Dependencies:** T13; deployment database decision; owner selects code license.
- **Do not:** add features during release unless separately approved.
- **Acceptance:** fresh-clone instructions, full test suite, secret scan, attribution, public demo, accurate status/limitations.
