# Data Dictionary — Planned Schema

**Status:** Proposed schema. Confirm actual feed fields and coverage during T05 before implementing the loader in T07.

## 1. General conventions
- GTFS IDs are stored as `TEXT` to preserve leading zeros and non-numeric identifiers.
- Times are stored as integer seconds from the GTFS service-day start. Values above 86,399 are valid and must not wrap to the next clock day during parsing.
- Dates are ISO `YYYYMMDD` in raw GTFS and ISO `YYYY-MM-DD` in application tables where appropriate.
- Nullable source fields remain nullable. Do not replace missing values with guessed defaults.
- Every derived field must be traceable to source fields or a documented assumption.

## 2. Source-aligned tables
### `feed_versions`
| Column | Type | Meaning |
| --- | --- | --- |
| `id` | INTEGER PK | Local feed version identifier |
| `downloaded_at` | TEXT | ISO-8601 timestamp with timezone |
| `source_url` | TEXT | Actual URL used for download |
| `sha256` | TEXT UNIQUE | Archive hash |
| `feed_start_date` | TEXT NULL | From `feed_info` when present |
| `feed_end_date` | TEXT NULL | From `feed_info` when present |

### `agency`
Store the fields used from `agency.txt`, including `agency_id` when supplied, name, URL, timezone, language, phone, and fare URL as nullable source fields. The actual requiredness depends on the GTFS feed structure.

### `stops`
| Column | Type | Meaning |
| --- | --- | --- |
| `stop_id` | TEXT PK | GTFS stop identifier |
| `stop_name` | TEXT | Display name |
| `stop_lat`, `stop_lon` | REAL NULL | WGS84 coordinates |
| `location_type` | INTEGER NULL | GTFS location type |
| `parent_station` | TEXT NULL | Parent station ID |
| `stop_code` | TEXT NULL | Public code, if present |
| `wheelchair_boarding` | INTEGER NULL | Source accessibility field |

Retain other source fields needed by the Explorer. Do not assume all feed rows are boarding stops; inspect `location_type`.

### `routes`
Store `route_id` PK, `agency_id`, `route_short_name`, `route_long_name`, `route_desc`, `route_type`, `route_color`, and `route_text_color` as nullable source fields where provided.

Add a separate evidence-based classification field:
- `service_category` TEXT: `transjakarta`, `mikrotrans`, `transjabodetabek`, or `unknown`.
- `classification_evidence` TEXT NULL: a short explanation/source for the category.

Never infer a category solely from an ID pattern or route name without recording evidence.

### `trips`
Store `trip_id` PK, `route_id` FK, `service_id`, `trip_headsign`, `direction_id`, `block_id`, and `shape_id` as nullable fields where supplied.

### `stop_times`
| Column | Type | Meaning |
| --- | --- | --- |
| `trip_id` | TEXT FK | Trip identifier |
| `stop_sequence` | INTEGER | Order within trip |
| `stop_id` | TEXT FK | Stop identifier |
| `arrival_s` | INTEGER NULL | Arrival time in service-day seconds |
| `departure_s` | INTEGER NULL | Departure time in service-day seconds |
| `timepoint` | INTEGER NULL | GTFS timepoint indicator, if present |
| `pickup_type` | INTEGER NULL | GTFS pickup rule |
| `drop_off_type` | INTEGER NULL | GTFS drop-off rule |
| **Primary key** | `(trip_id, stop_sequence)` | |

GTFS arrival/departure values are conditionally required. Preserve nulls when permitted by the specification; the validator must determine whether a particular row has enough information for routing.

### `calendar` and `calendar_dates`
Store weekly service flags and start/end dates from `calendar.txt`. Store exceptions with PK `(service_id, service_date)` and `exception_type` (added/removed). If `calendar.txt` is absent, validate whether `calendar_dates.txt` provides the necessary service-date definition before accepting the feed.

### `frequencies`
| Column | Type | Meaning |
| --- | --- | --- |
| `trip_id` | TEXT FK | Referenced trip |
| `start_s` | INTEGER | First departure of the frequency window |
| `end_s` | INTEGER | End of frequency window |
| `headway_s` | INTEGER | Positive headway in seconds |
| `exact_times` | INTEGER NULL | `0`/empty = frequency-based; `1` = schedule-based frequency representation |
| **Primary key** | `(trip_id, start_s)` | |

This table is optional. A missing `frequencies.txt` does not mean the feed has no schedule.

### `transfers`
Preserve all six nullable GTFS matching identifiers: `from_stop_id`, `to_stop_id`, `from_route_id`, `to_route_id`, `from_trip_id`, and `to_trip_id`. Also store `transfer_type` and `min_transfer_time` (nullable). Use a stable local row ID if the source permits duplicate-looking records or composite nullable keys complicate SQLite constraints.

Do not simplify transfers to only a from-stop/to-stop pair. Specific rules may apply to a pair of trips or routes. Preserve the complete source row so the router can apply the GTFS matching rules.

### `shapes`
Store `shape_id`, `shape_pt_lat`, `shape_pt_lon`, and `shape_pt_sequence`; retain `shape_dist_traveled` if present.

## 3. Derived tables
### `route_patterns`
A `pattern_id` groups trips only when their ordered stop sequence is the same for the relevant route/direction. Store route ID, direction, and a representative trip only as convenient references. Do not assume all trips in a pattern have identical running times.

### `pattern_stops`
Store `(pattern_id, position)` and `stop_id`. Keep trip-specific arrival/departure values in `stop_times`; do not move variable travel times into a pattern-level field unless EDA proves they are invariant.

### `walk_links`
Store `from_stop_id`, `to_stop_id`, `distance_m`, `distance_method`, and optional `source_transfer_row_id`. A derived proximity link must be labelled `straight_line_estimate`; it is not a verified pedestrian path. Explicit GTFS transfer records take precedence and can forbid or constrain a connection.

## 4. Fare reference data
### `fare_rules`
Suggested columns: `category`, `amount_idr`, `duration_minutes`, `valid_from`, `valid_to`, `source_url`, `source_note`, `legal_text_verified`, and `status`.

Keep fare rules in a reviewed reference CSV, not hard-coded in Python. Do not set `legal_text_verified=1` until T02 has checked the applicable official legal text. A value supported by an official public announcement but not yet checked against the full regulation should remain visibly provisional.

## 5. In-memory objects
### `JourneyLeg`
Potential fields: `leg_type` (`walk` or `ride`), `from_stop_id`, `to_stop_id`, `route_id`, `trip_id`, `departure_s`, `arrival_s`, `wait_s`, `walk_m`, and `time_estimation_method`.

### `Journey`
Potential fields: `legs`, `departure_datetime`, `arrival_datetime`, `expected_duration_s`, `min_duration_s`, `max_duration_s`, `transfers`, `estimated_walk_m`, `fare_idr` (nullable), `fare_status`, and a list of assumptions/warnings.

The actual implementation may adjust these objects after the feed is inspected. Update this document before changing the schema.
