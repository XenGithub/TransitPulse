# Development Roadmap

**Planning estimate:** approximately 16 weeks from January 2027 at 8–10 hours per week. This is a planning estimate, not a delivery promise. The owner approves each milestone before the next begins.

## 1. Milestones
| Milestone | Weeks | Tasks | Exit criteria |
| --- | --- | --- | --- |
| M0 — Discovery and source verification | 1–2 | T01, T02 | User problem reviewed; official GTFS license and fare references checked; unresolved items recorded |
| M1 — Repository and data foundation | 3–5 | T03–T07 | Reproducible feed acquisition, EDA, validation, and SQLite build |
| M2 — Core journey logic | 6–9 | T08–T11 | Geo utilities, toy routing tests, fare handling, ranking, and explanations pass review |
| M3 — User interface | 10–12 | T12 | Explorer and Planner work locally with source/estimate labels |
| M4 — Evaluation | 13–14 | T13 | Feasibility, sensitivity, user testing, and limitations are documented |
| M5 — Release | 15–16 | T14 | Fresh clone setup, tests, attribution, demo, and deployment review complete |

T03–T07 may begin while T01 interviews are being arranged. Do not implement T09 until T01 supports continuing with the problem and T05 has established which GTFS patterns the router must handle.

## 2. Owner-led tasks

### T01 — User interviews and competitor comparison
- **Objective:** Test the product problem hypothesis.
- **Scope:** Conduct 5–8 short interviews with daily or occasional Transjakarta users. Compare Google Maps, TJ: Transjakarta, Moovit, and JAKI on the same five representative trips where the feature is available.
- **Files:** `docs/research/interviews.md`, `docs/research/competitors.md`.
- **Dependencies:** None.
- **Acceptance:** At least five anonymised interviews; separate observed facts from opinions; record whether the problem hypothesis should be kept, changed, or dropped.
- **Privacy:** No names, phone numbers, precise home/work addresses, or identifiable quotes in Git.

### T02 — License and fare verification
- **Objective:** Confirm data reuse conditions and document fare policy accurately.
- **Scope:** Open the Transjakarta PPID information page and capture the current attribution/license wording; identify the official GTFS download action; obtain and read the applicable official fare regulation/legal text; compare it with the 26 December 2026 Dishub announcement.
- **Files:** `docs/DATA_SOURCES.md`, `ATTRIBUTION.md`, `data/reference/fare_rules.csv`, `docs/ALGORITHM_DESIGN.md` (proposed changes only; obtain approval before editing).
- **Dependencies:** None.
- **Acceptance:** Official source URLs and access dates recorded; every fare row has a source and scope; edge cases not resolved by the legal text remain unknown. Never mark a value legally verified based only on a media summary.

## 3. Implementation tasks

### T03 — Repository skeleton
- **Objective:** Create a runnable empty Python project.
- **Files:** `pyproject.toml`, `.gitignore`, `ATTRIBUTION.md`, `.kiro/steering/{product,tech,structure}.md`, `src/transitpulse/{__init__,config}.py`, `app/Home.py`, `tests/test_smoke.py`, required empty package folders.
- **Dependencies:** None.
- **Acceptance:** `pip install -e ".[dev]"`, `pytest`, and `ruff check .` succeed; raw and processed data folders are ignored.

### T04 — Download official GTFS
- **Objective:** Create a traceable, repeatable download process.
- **Files:** `src/transitpulse/ingest/download.py`, `tests/test_download.py`.
- **Dependencies:** T03 and T02 confirmation of the official download action.
- **Acceptance:** Download uses the confirmed official URL; records timestamp/source URL/SHA-256; handles timeout, HTTP failure, HTML instead of ZIP, and repeat downloads; previous files remain intact on failure.
- **Testing:** Mocked responses only; unit tests do not require network access.

### T05 — First-look EDA
- **Objective:** Understand the feed before designing the parser and router around assumptions.
- **Files:** `notebooks/01_first_look.ipynb`, `data/reference/service_categories.csv`, `docs/DATA_DICTIONARY.md`, `docs/DATA_SOURCES.md`, `docs/research/gtfs_inspection.md`.
- **Dependencies:** T04.
- **Acceptance:** Report files, columns, row counts, missing values, time ranges, calendar coverage, frequency/transfer types, coordinate checks, and evidence for each route category. Every unknown remains explicitly unknown.
- **Testing:** Notebook runs from a clean kernel against the downloaded local feed; do not commit the raw archive.

### T06 — GTFS validators and quality report
- **Objective:** Detect structural and data-quality problems before loading.
- **Files:** `src/transitpulse/validate/{checks,report}.py`, `tests/test_validate.py`, `tests/fixtures/broken_gtfs/`.
- **Dependencies:** T04, T05.
- **Acceptance:** Checks required files/columns, primary IDs, foreign references, service times, coordinates, frequency windows, transfer types, and date coverage. Every check reports pass/fail/not-applicable with examples. Critical failures return a non-zero exit. No silent fixes.

### T07 — SQLite loader
- **Objective:** Build the processed database reproducibly.
- **Files:** `src/transitpulse/db.py`, `src/transitpulse/ingest/{build,load}.py`, `tests/test_load.py`.
- **Dependencies:** T06.
- **Acceptance:** Schema follows the reviewed data dictionary; identifiers remain text; times above 24:00 are preserved; nullable values remain nullable; row counts reconcile or differences are explained; failed builds do not replace the previous database.

### T08 — Geographic utilities and transfer links
- **Objective:** Support stop proximity, estimated walking, and valid transfers.
- **Files:** `src/transitpulse/geo.py`, `src/transitpulse/ingest/walk_links.py`, `tests/test_geo.py`.
- **Dependencies:** T07.
- **Acceptance:** Haversine calculation has hand-checked tests; constants live in config; no self-links; explicit forbidden transfers are never bypassed by proximity links; estimated distance is labelled.

### T09 — Time-dependent routing on toy GTFS
- **Objective:** Implement and understand the fastest journey search before testing on the full network.
- **Files:** `src/transitpulse/routing/{graph,dijkstra,journeys}.py`, `tests/test_routing.py`, `tests/fixtures/toy_gtfs/`.
- **Dependencies:** T01, T05, T07, T08; C06 review recommended.
- **Acceptance:** Search state and supported transfer rules are documented; fixed schedules use next-departure logic; frequency-based service is treated according to `exact_times`; service-day and after-midnight cases pass; owner can trace a hand-calculated search.

### T10 — Date-aware fares
- **Objective:** Estimate Transjakarta fare only where rules and service classification support it.
- **Files:** `src/transitpulse/fares.py`, `data/reference/fare_rules.csv`, `tests/test_fares.py`.
- **Dependencies:** T02, T05, T07.
- **Acceptance:** No hard-coded fare amounts in Python; unknown service category/rule returns unknown; the MVP never applies the MRT/LRT integrated fare formula to a Transjakarta-only trip; legal verification status is visible.

### T11 — Candidate ranking and explanations
- **Objective:** Compare found journeys against user preferences.
- **Files:** `src/transitpulse/ranking.py`, `src/transitpulse/explain.py`, `tests/test_ranking.py`, `tests/test_explain.py`.
- **Dependencies:** T09, T10.
- **Acceptance:** Deduplication, dominance, all four preferences, 15-minute threshold, fare-unknown handling, ties, and single-candidate cases pass. No AI API calls.

### T12 — Explorer and Planner UI
- **Objective:** Make the core usable in a local Streamlit app.
- **Files:** `app/Home.py`, `app/pages/{1_Explorer,2_Planner}.py`, `src/transitpulse/search.py`, `tests/test_search.py`, `tests/test_app.py`.
- **Dependencies:** T07, T08 for Explorer; T11 for Planner.
- **Acceptance:** Stop search, stop/route map, candidate comparison, source/feed date, assumptions, and “scheduled estimate, not live” labels work; phone-width checklist passes.

### T13 — Evaluation
- **Objective:** Measure feasibility, explainability, and limitations.
- **Files:** `notebooks/02_evaluation.ipynb`, `data/reference/od_pairs.csv` (synthetic or non-sensitive test pairs only), `docs/EVALUATION.md`, `docs/LIMITATIONS.md`.
- **Dependencies:** T11, T12.
- **Acceptance:** PRD targets are reported as met/not met with sample size and method; failed routes and candidate-generation limitations are documented; sensitivity tests are reproducible.

### T14 — Portfolio release
- **Objective:** Publish a reliable portfolio version without adding last-minute features.
- **Files:** `README.md`, `docs/LIMITATIONS.md`, `docs/images/`, deployment configuration, selected documentation updates.
- **Dependencies:** T13; database deployment decision; code license chosen by owner.
- **Acceptance:** Fresh clone follows README; tests pass; attribution is visible; no secrets/raw datasets/personal data are committed; deployed claims match tested features.

## 4. Owner learning checkpoints
Before moving on, the owner should be able to explain:
- T04: HTTP download, SHA-256, and why raw data is preserved.
- T05: DataFrame inspection, missing values, ID relationships, and GTFS time formats.
- T07: SQLite tables, primary/foreign keys, and transaction-based replacement.
- T08: latitude/longitude and Haversine distance.
- T09: priority queue, Dijkstra, service day, waiting time, and transfer rules.
- T10: date-aware rules and why unknown fare must stay unknown.
- T11: candidate set versus global optimum and ranking criteria.

Do not advance solely because an AI agent reports completion. The owner should inspect the changes and understand the central logic.
