# Kiro Crew Review Tasks

Crew tasks are independent reviews or test-design assignments. They do not implement application features, merge branches, change owner-controlled documents, or run scheduled/background jobs. Each agent writes only to its assigned file under `docs/reviews/`.

## Common instructions for every Crew agent
1. Read the root `AGENTS.md` first.
2. Read the relevant source-of-truth documents for the assigned review.
3. Confirm the actual repository state before drawing conclusions. Do not assume an implementation exists because a task description mentions it.
4. Do not edit application source code. Do not edit the PRD or other owner-controlled documents.
5. Write only the assigned review file.
6. Report each finding with: severity (`blocker`, `major`, `minor`, or `informational`), file and line/section, evidence, impact, suggested fix, and what was not checked.
7. Never invent test output. If the agent cannot run the environment, say so.

## C01 — GTFS data quality review
- **Read:** `AGENTS.md`, `docs/DATA_SOURCES.md`, `docs/DATA_DICTIONARY.md`, T05 EDA, T06 validator implementation/report.
- **Write:** `docs/reviews/C01_data_quality.md`.
- **Dependencies:** T06.
- **Review:** Required/optional files, conditional fields, IDs, references, times above 24:00, calendars, `frequencies`, `exact_times`, `transfers`, categories, and coordinate plausibility.
- **Acceptance:** Coverage table for every validator check, with evidence and untested items.

## C02 — Routing and ranking review
- **Read:** `AGENTS.md`, `docs/ALGORITHM_DESIGN.md`, `docs/DATA_DICTIONARY.md`, routing/ranking source and tests.
- **Write:** `docs/reviews/C02_routing.md`.
- **Dependencies:** T11.
- **Review:** Service-day handling, next scheduled departure, fixed/frequency distinction, transfer rules, state representation, candidate generation, dominance, 15-minute preference threshold, and unknown fares.
- **Acceptance:** At least five reproducible toy cases compared with hand calculations. Identify whether candidate ranking is only over a heuristic candidate set.

## C03 — UI usability and honesty review
- **Read:** `AGENTS.md`, `docs/PRD.md`, `docs/ALGORITHM_DESIGN.md`, UI source.
- **Write:** `docs/reviews/C03_ui.md`.
- **Dependencies:** T12.
- **Review:** Mobile width, empty/error states, colour-independent meaning, source/date labels, scheduled-not-live warnings, estimated walking labels, unknown fare, and accessibility basics.
- **Acceptance:** Each UI requirement marked pass/fail/not checked; include screenshots only if captured from the actual application.

## C04 — Documentation consistency review
- **Read:** `AGENTS.md` and all project documentation plus the implementation state that exists.
- **Write:** `docs/reviews/C04_docs.md`.
- **Dependencies:** End of each milestone.
- **Review:** File names, task IDs/dependencies, schema names, package layout, commands, status claims, and whether planned functionality is described as working.
- **Acceptance:** Every mismatch cites both locations. No unverified claim is silently corrected.

## C05 — Security and licensing review
- **Read:** `AGENTS.md`, `docs/DATA_SOURCES.md`, `ATTRIBUTION.md`, `.gitignore`, dependency files, repository history.
- **Write:** `docs/reviews/C05_security_licensing.md`.
- **Dependencies:** T03; repeat before T14.
- **Review:** Secrets, `.env`, raw archives, databases, personal interview data, dependency licenses, Transjakarta attribution, OpenStreetMap attribution/tile policy, and Git history.
- **Acceptance:** Record commands and outcomes without copying secret values into the report.

## C06 — Independent routing test design
- **Read:** `AGENTS.md`, `docs/ALGORITHM_DESIGN.md`, relevant GTFS specification pages. Do not read routing implementation before designing expected results.
- **Write:** `docs/reviews/C06_expected_journeys.md`.
- **Dependencies:** T03; needed before or during T09.
- **Review:** Create a small synthetic network with hand-calculated cases for next-departure timing, one transfer, minimum transfer time, forbidden transfer, frequency-based wait, inactive service, after-midnight service, and no route.
- **Acceptance:** Each test includes input tables, assumptions, arithmetic, and expected result. Owner independently recalculates at least three cases.
