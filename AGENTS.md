# AGENTS.md — TransitPulse

Read this file before doing any work in this repository. Then read the task-specific documents listed below.

## Project summary
TransitPulse is an explainable Transjakarta journey planner and stop/route explorer for Jakarta. It helps a commuter compare available journey options and understand the trade-offs in scheduled time, transfers, estimated walking distance, and fare when fare rules are verified.

TransitPulse is an independent student portfolio project. It is not affiliated with PT Transportasi Jakarta or the Jakarta Provincial Government. It is not intended to replace official service information or turn-by-turn navigation.

**Owner context:** The owner is a first-year Data Science student. All implementation must remain understandable and explainable by the owner. Explain important code and decisions in Indonesian; keep code, identifiers, docstrings, and project documentation in English.

## Source of truth
When documents conflict, stop and report the conflict. Do not silently choose one.

1. `docs/PRD.md` — product scope and acceptance criteria.
2. `docs/ALGORITHM_DESIGN.md` — routing, alternatives, ranking, and fare assumptions.
3. `docs/ARCHITECTURE.md` and `docs/DATA_DICTIONARY.md` — application structure and data model.
4. `docs/DATA_SOURCES.md` — approved sources, licenses, and known limitations.
5. `docs/DEVELOPMENT_ROADMAP.md`, `docs/KIRO_TASKS.md`, and `docs/CREW_TASKS.md` — task order and responsibilities.

## Current project state
At the documentation handoff, the repository is documentation-only. No application code exists. The official GTFS feed has not yet been downloaded or inspected by this project. Do not describe planned features as implemented or validated.

## Working rules
- Work on **one task ID at a time**. Use a branch such as `task/T03-repository-skeleton`.
- Before implementation, state the task objective, planned files, dependencies, commands/tests, risks, and assumptions. Wait for the owner's approval.
- Edit only the files listed in the approved task. Ask before changing scope or unrelated files.
- Do not start the next task without approval.
- Only one agent may edit a shared file at a time. Review agents write only to their assigned `docs/reviews/` file.
- Never invent data, API responses, test results, user research findings, performance measurements, or data-source claims.
- Never present scheduled estimates as live information.
- Do not use unofficial Transjakarta endpoints, private APIs, MQTT brokers, or scraping. Do not reverse-engineer private services.
- Do not add Machine Learning, FastAPI, new external services, GeoPandas, or a new dependency without explaining the need and obtaining owner approval.
- Do not put secrets, `.env` files, raw GTFS archives, generated databases, or personal interview data in Git.
- Do not commit user names, contact details, exact home/work addresses, or identifiable interview notes.

## Approved initial stack
- Python 3.12
- pandas
- SQLite through Python's built-in `sqlite3`
- Streamlit
- Folium and `streamlit-folium`
- pytest
- Ruff

A dependency is not approved merely because it appears in an agent's suggestion. Keep the project small and explainable.

## Code and data conventions
- Follow PEP 8 and use type hints.
- Use small functions with clear inputs and outputs.
- Add units to variable/field names where helpful: `walk_m`, `wait_s`, `fare_idr`, `arrival_s`.
- Store time values as integer seconds and money as integer rupiah. Preserve GTFS identifiers as text so leading zeros are not lost.
- Interpret service times in the agency timezone; the application timezone is `Asia/Jakarta`.
- Preserve GTFS service times greater than `24:00:00`; do not force them into a 0–23 hour clock.
- Core modules under `src/transitpulse/` must not import Streamlit. UI code belongs under `app/`.
- Retain the source fields needed to explain how a derived value was calculated.

## Testing requirements
- Run `pytest` and `ruff check .` before declaring a coding task complete.
- Unit tests must run offline using fixtures under `tests/fixtures/`.
- Expected routing and fare results must be hand-calculated before being used as test expectations. Do not copy expected values from the program under test.
- If a command cannot be run, state that clearly; never claim it passed.

## Git rules
- Make small commits after the owner reviews a completed task.
- Use imperative commit messages with the task ID, for example: `T06: add GTFS validation checks`.
- Never force-push or rewrite shared history without explicit owner approval.

## Required handoff report
At the end of every task, report:
1. Files created, edited, or deleted.
2. Commands run and their actual results.
3. Tests run, passed, failed, or not run.
4. Explanation of important functions and decisions for a beginner, in Indonesian (standard technical terms may remain in English).
5. What the owner should understand before the next task.
6. Assumptions, limitations, and open questions.
7. Credits used, if the environment exposes that information; do not guess.

Keep documentation in sync with code, but ask before editing documents outside the approved task scope.
