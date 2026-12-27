# TransitPulse

**Your Journey. Your Preferences. Your Best Route.**

TransitPulse is a student portfolio project: an explainable Transjakarta journey planner and stop/route explorer focused initially on Jakarta.

> **Project status: documentation and validation phase. The application has not been implemented.**

## Problem hypothesis
Commuters may find it difficult to compare journey alternatives because the trade-offs between scheduled duration, transfers, walking, and fare are not always clear in one view. This is a hypothesis to validate through interviews and first-hand comparison with existing services. It is not an established claim that current transit applications are inadequate.

## MVP direction
The first version is limited to services represented in a verified official Transjakarta GTFS feed and to the features supported by the inspected data.

Planned capabilities:
- Search for Transjakarta stops by name.
- Select origin and destination stops.
- Show up to three distinct candidate journeys when alternatives can be found.
- Compare scheduled/estimated duration, transfers, estimated walking distance, and fare only when fare rules and service categories are sufficiently verified.
- Rank the candidate set by fastest, fewer transfers, less walking, or cheapest.
- Explain the gains and trade-offs using values calculated by the application.
- Explore stops, routes, and route shapes on a map.
- Show the feed version/date, data source, assumptions, and limitations.

## Not in the first version
- MRT Jakarta, LRT Jakarta, KRL, and other non-Transjakarta operators.
- Live arrivals, vehicle positions, service alerts, and real-time traffic.
- Crowd/occupancy predictions or reliability scores.
- Turn-by-turn street navigation, accounts, ticketing, and payment.
- Machine Learning.

These features may be reconsidered only when suitable data, permissions, and validation are available.

## Planned technology
Python 3.12 · pandas · SQLite · Streamlit · Folium · streamlit-folium · pytest · Ruff

## Documentation
| File | Purpose |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Instructions for coding and review agents |
| [`docs/PRD.md`](docs/PRD.md) | Product requirements and acceptance criteria |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Application components and data flow |
| [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) | Source status, licensing, and limitations |
| [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) | Planned database schema |
| [`docs/ALGORITHM_DESIGN.md`](docs/ALGORITHM_DESIGN.md) | Routing, candidate generation, ranking, fare rules |
| [`docs/DEVELOPMENT_ROADMAP.md`](docs/DEVELOPMENT_ROADMAP.md) | Milestones and owner-led tasks |
| [`docs/KIRO_TASKS.md`](docs/KIRO_TASKS.md) | Implementation task definitions |
| [`docs/CREW_TASKS.md`](docs/CREW_TASKS.md) | Independent review tasks for Kiro Crew |

## Planned local setup (not available yet)
The commands below become valid after task T03 creates the Python package and `pyproject.toml`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
pytest
ruff check .
```

The feed download/build commands and Streamlit app command will be documented after their corresponding tasks are implemented and tested. Do not assume they work before then.

## Data attribution
The official Transjakarta PPID page currently states that **GTFS Static Transjakarta © 2026 by PT Transportasi Jakarta is licensed under CC BY 4.0**. Attribution must be retained and any modifications must be indicated. See `docs/DATA_SOURCES.md` and `ATTRIBUTION.md` (to be created in T03).

Map data and map tiles have separate attribution and usage requirements. See the OpenStreetMap copyright and tile usage policy links in `docs/DATA_SOURCES.md`.

## Privacy and research
Interview notes must be anonymised. Do not commit names, phone numbers, precise home/work addresses, or other personal data. Store only non-identifying summaries that are needed to support product decisions.

## License
The code license has not been selected. Do not add a license badge or claim that the code is open source until the owner chooses a license. Data licenses remain separate from the code license.
