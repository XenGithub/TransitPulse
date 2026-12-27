# Architecture

**Status:** Proposed architecture; subject to feed inspection and owner approval.

## 1. High-level design
A single Python application with a prebuilt SQLite database. No separate backend service is planned for the MVP.

## 2. Data flow
1. **Acquire:** download the official GTFS archive from the link confirmed on the official Transjakarta PPID page; record timestamp, source URL, and SHA-256.
2. **Inspect:** list files, columns, row counts, missing values, date coverage, and referential integrity. Save a quality report.
3. **Validate:** reject critical structural errors. Warnings must remain visible; the loader must not silently modify source data.
4. **Transform:** parse GTFS times without losing values above 24:00, preserve identifiers as text, and derive only documented helper tables.
5. **Build:** build a temporary SQLite database and replace the prior database only after all checks pass.
6. **Core services:** stop search, service calendar lookup, time-dependent journey search, fare calculation, candidate ranking, and explanation generation.
7. **UI:** Streamlit pages call the core modules. Folium renders the available stops and route shapes.

## 3. Proposed repository layout
```text
TransitPulse/
├── AGENTS.md
├── README.md
├── ATTRIBUTION.md                 # created in T03
├── pyproject.toml                 # created in T03
├── .gitignore                     # created in T03
├── .kiro/
│   └── steering/
│       ├── product.md
│       ├── tech.md
│       └── structure.md
├── app/
│   ├── Home.py
│   └── pages/
├── data/
│   ├── raw/                       # ignored by Git
│   ├── processed/                 # ignored by Git
│   ├── reference/                 # small reviewed CSVs; committed
│   └── sample/                    # small synthetic examples only
├── docs/
│   ├── PRD.md
│   ├── ARCHITECTURE.md
│   ├── DATA_SOURCES.md
│   ├── DATA_DICTIONARY.md
│   ├── ALGORITHM_DESIGN.md
│   ├── DEVELOPMENT_ROADMAP.md
│   ├── KIRO_TASKS.md
│   ├── CREW_TASKS.md
│   ├── research/
│   └── reviews/
├── notebooks/
├── src/
│   └── transitpulse/
│       ├── __init__.py
│       ├── config.py
│       ├── geo.py
│       ├── db.py
│       ├── fares.py
│       ├── ranking.py
│       ├── explain.py
│       ├── search.py
│       ├── ingest/
│       ├── validate/
│       └── routing/
└── tests/
    ├── fixtures/
    └── ...
```

## 4. Module boundaries
| Module | Responsibility | Must not do |
| --- | --- | --- |
| `ingest` | Download, parse, and build a versioned database | Make product/UI decisions |
| `validate` | Check GTFS structure, values, and relationships | Silently repair or delete source records |
| `db` | Database schema and read/write helpers | Contain Streamlit code |
| `routing` | Service-day handling and candidate journey search | Import `app`, `ranking`, or `explain` |
| `geo` | Haversine distance and nearby-stop utilities | Claim straight-line distance is a pedestrian route |
| `fares` | Date- and category-aware fare estimate | Guess unknown route categories or fare rules |
| `ranking` | Order generated candidates by selected preference | Claim the candidates are exhaustive |
| `explain` | Turn computed differences into plain-language text | Invent differences or unsupported claims |
| `search` | Stop-name and nearby-stop lookup | Call private APIs |
| `app` | User interface and map display | Duplicate core routing/business logic |

## 5. Important design decisions
| Choice | Reason | Alternative | Trade-off |
| --- | --- | --- | --- |
| Python 3.12 | Fits the owner's learning path | Other runtime | Requires Python installation |
| pandas | Familiar and suitable for tabular GTFS inspection | Polars | pandas is widely used in the owner's coursework |
| SQLite | One local database file; no server | PostgreSQL/PostGIS | Spatial operations remain simple Python calculations |
| Streamlit + Folium | Fast Python prototype | React + Leaflet | Less control over highly interactive UI |
| Time-dependent Dijkstra for fastest journey | Can evaluate the next feasible departure from the current arrival time | Static weighted graph | Requires careful service-calendar and timetable handling |
| Candidate generation by route exclusion | Understandable starting heuristic | K-shortest/Pareto journey algorithms | Does not guarantee every useful alternative is found |
| No GeoPandas initially | Avoid an unnecessary dependency | GeoPandas | Reconsider only if spatial analysis requires it |

## 6. Time and transit representation
- Agency times use the timezone declared in GTFS; the product operates in `Asia/Jakarta`.
- Store parsed GTFS service times as integer seconds from the service-day start. A time such as `25:10:00` must remain 90,600 seconds, not wrap to 01:10 on the same service day.
- A trip with a fixed timetable uses `stop_times.txt` to find the next available departure.
- A trip represented in `frequencies.txt` is handled according to `exact_times`: exact departures for `1`; headway-based estimate for `0` or an empty value.
- Do not treat `frequencies.txt` as mandatory. It is optional in the GTFS Schedule specification.
- Service activity is determined from `calendar.txt` and `calendar_dates.txt`, including exceptions.

## 7. Transfer handling
Preserve the full applicable `transfers.txt` record, including nullable from/to stop, route, and trip identifiers, `transfer_type`, and `min_transfer_time`. Apply the most specific matching rule according to the GTFS specification. If the implementation does not support a transfer type that is present in the feed, stop or clearly exclude the affected journey; do not silently treat it as an ordinary walk.

GTFS transfer type values include 0–5. The feed inspection task must establish which values are actually present before the routing task finalises support. `transfer_type=3` means the specified transfer is not possible.

## 8. Failure behaviour
| Situation | Expected behaviour |
| --- | --- |
| Download fails | Keep the previous raw archive/database; report the error. |
| Feed has critical structural errors | Do not build or replace the database. |
| `frequencies.txt` is absent | Continue with fixed schedules where valid `stop_times.txt` data exists. |
| A trip lacks enough time data for routing | Exclude it with a quality finding; do not invent times. |
| Unsupported transfer rule appears | Report it and prevent affected transfer from being treated as valid. |
| No stop within search radius | Show “No stop found in this area”. |
| No active service at requested time | Show “No service found for this time”. |
| Fare category or rule is unknown | Display “Fare unknown”; do not infer a price. |
| Map tiles cannot load | Keep textual stop/route information usable where possible. |

## 9. Configuration and caching
Keep tunable constants in `config.py`. Cache a loaded, immutable database/graph resource in the Streamlit layer only. Do not import Streamlit in core modules.

## 10. Deployment decision
Before T14, decide whether deployment builds the database during deployment or ships a processed database. Any shipped data must satisfy the data license and attribution requirements. Raw GTFS downloads and personal data must not be committed.
