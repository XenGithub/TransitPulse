# Data Sources and Data Governance

**Last reviewed:** 2026-12-28 (T02 license/fare verification pass)  
**Important:** No GTFS archive has yet been downloaded or inspected by this project. A publisher's statement, a third-party catalogue entry, and a locally validated dataset are different evidence levels.

## 1. Status definitions
- **Official statement checked:** information is visible on an official publisher/government page.
- **Official file not yet inspected:** the publisher provides or describes a dataset, but the project has not downloaded and validated its contents.
- **Third-party report:** a non-publisher source describes the data; use only as a lead, not as proof.
- **Unverified:** not confirmed by this project.

## 2. Primary source — Transjakarta GTFS Static
| Item | Current finding | Status |
| --- | --- | --- |
| Publisher | PT Transportasi Jakarta | Official statement checked |
| Official information/download page | https://ppid.transjakarta.co.id/informasi/berkala | Official page checked |
| Description | Section H describes Transjakarta service data in standardised GTFS format | Official statement checked |
| License statement | “GTFS Static Transjakarta © 2026 oleh PT Transportasi Jakarta dilisensikan di bawah CC BY 4.0.” (confirmed verbatim in section H, accessed 2026-12-28) | Official statement checked |
| Download action | Section H "Unduh" link on the PPID page above (accessed 2026-12-28) | Official statement checked |
| Direct archive URL | https://ppid.transjakarta.co.id/informasi/berkala/gtfs — copied by the owner from the official section H "Unduh" link on the PPID page (accessed 2026-12-28); not taken from a third-party project. On 2026-12-28 this URL returned a valid ZIP archive of 2,499,759 bytes with SHA-256 `6f0c4f9161f3e930efe72d0cefc205dcbcb5fd74d9b8f013a3343d23131fc297`; the archive contents are not yet inspected (that happens in T05/T06). | Official statement checked |
| Feed contents, counts, coverage | Measured locally in T05 (see section 2.1) | Locally inspected (T05) |
| Update frequency | Not stated in the feed (no `feed_info.txt`) | Still unknown |
| Missing values and data quality | First look in T05; full validation is T06 | Locally inspected (T05) |

### 2.1 T05 first-look inspection result (2026-12-28)

Measured locally from
`data/raw/transjakarta_gtfs_20261228T123433_413330+0700.zip`
(SHA-256 `6f0c4f9161f3e930efe72d0cefc205dcbcb5fd74d9b8f013a3343d23131fc297`)
by running `notebooks/01_first_look.ipynb` from a clean kernel. These are
**scheduled** data facts, not live information. Full validation is T06.

**Archive.** 13 `.txt` files: agency, calendar, fare_attributes, fare_rules,
frequencies, routes, shapes, stop_times, stops, ticketing_deep_links,
ticketing_identifiers, transfers, trips. No `calendar_dates.txt` and no
`feed_info.txt`.

**Counts.** routes = 241, trips = 694, stops = 8,149, stop_times = 25,715.

Each previously reported claim, checked against the local feed:

| Reported claim | T05 local finding | Mark |
| --- | --- | --- |
| `frequencies.txt` is optional | Present. 694 of 694 trips and 241 of 241 routes have frequency rows; 0 trips and 0 routes have none. `exact_times`: 746 rows `0`, 1 row `1`. `headway_secs` min 180 s, max 8400 s. | Confirmed |
| `stop_times.txt` may contain times > 24:00:00 | `departure_time` from `00:00:10` to `23:45:41`; no hour ≥ 24 (`over_24h_count = 0`). The GTFS rule still applies; code must keep such times. | Confirmed as a rule; not observed in this feed |
| `transfers.txt` is optional; rules must be respected | Present: 14 rows, all `transfer_type = 0`. No forbidden (`3`) transfers. `min_transfer_time` empty on all rows. | Confirmed |
| `exact_times` separates frequency-based from compressed schedules | Field present; values `{0: 746, 1: 1}`. | Confirmed |
| Date coverage from `calendar` and `calendar_dates` | `calendar.txt` has 7 service_ids. `calendar_dates.txt` is absent, so no exception dates exist in this feed. | Corrected: only `calendar.txt` exists; holiday exceptions are still unknown |
| Station structure (`parent_station`) | 603 of 8,149 stops have `parent_station`. `location_type`: 7,805 `0`, 274 `1`, 70 blank. | Confirmed (partial coverage) |
| Route geometry (`shapes.txt`) | Present; 694 of 694 trips have a `shape_id`. | Confirmed |
| Route/service categories | `route_type = 3` for all 241 routes. `route_desc` filled for 241 of 241. Mapped to `docs/DATA_DICTIONARY.md` values: mikrotrans 98, transjakarta 95, transjabodetabek 18, unknown 30. 64 rows flagged as an assumption (`Angkutan Umum Integrasi` → `transjakarta`). Saved in `data/reference/service_categories.csv`. | Confirmed; one mapping assumption recorded |
| Coordinate plausibility | lat −6.60193..−6.03990, lon 106.61473..107.17046; 0 unparseable. With the provisional owner box (lat −7.0..−5.8, lon 106.3..107.3), 0 stops fall outside. | Confirmed for this box; box is provisional, final bounds set in T06 |

**Anomaly (not fixed).** `calendar.start_date` minimum is `20040115`
(year 2004); `end_date` maximum is `20271231`. The 2004 date looks implausible.
T06 must flag it. `feed_info.txt` is absent, so the feed version/date is still
unknown. The meaning of the `ticketing_*` files and columns is out of T05 scope
and still unknown.

**Reuse conditions:** CC BY 4.0 requires appropriate attribution, a link to the license, and an indication of changes. Check the publisher's current page again when the feed is downloaded. Keep a copy or record of the attribution text and access date.

## 3. Fare information — 2027 announcement
The official Jakarta Dishub announcement dated 26 December 2026 states the following policy information:
- Transjakarta-only journeys: maximum Rp5,000 for up to three hours, including transfers among BRT, Non-BRT, and Mikrotrans.
- Mikrotrans-only journeys without switching service: Rp2,000 for up to three hours.
- Transjabodetabek, excluding Transbandara: Rp10,000 for up to three hours.
- Integrated journeys involving Transjakarta, MRT Jakarta, and LRT Jakarta are described separately using a Rp2,500 initial amount plus Rp250/km, capped at Rp10,000 over up to three hours.
- The announcement says the broader implementation is experienced from 2 January 2027 because the Rp1 special fare remains on 1 January 2027.

Official announcement:  
https://dishub.jakarta.go.id/dekat-bersahabat-jauh-lebih-hemat-tarif-integrasi-transum-jakarta-rp250-per-kilometer-maksimal-rp10-000/

**Scope warning:** the MVP does not include MRT/LRT journeys, so it must not apply the integrated cross-mode formula to Transjakarta-only journeys. Do not implement the fare table as legally final while the applicable official regulation remains unread. Legal fare verification is an **open follow-up**: recheck it before T10 (fare engine) and again before T14 (release), reading the complete legal text and resolving edge cases including time-window start/end, service combinations, and Transjabodetabek classification. The press announcement is official information but is not a substitute for the complete legal text.

### 3.1 T02 fare verification result (2026-12-28)

**Status: NOT legally verified. `verified=0` for every row in
`data/reference/fare_rules.csv`.**

- Attempted to open Pergub DKI Jakarta No. 31/2026 on the official legal
  database (JDIH): tried
  <https://jdih.jakarta.go.id/dokumen/detail/peraturan-gubernur-nomor-31-tahun-2026>
  and searched <https://jdih.jakarta.go.id/> on 2026-12-28. The detail URL
  returned only the JDIH homepage template, not a document; the site search
  returned 0 matches. **The regulation could not be opened or confirmed to
  exist from here.** No article number is cited, so no fare is marked verified.
- The only fare evidence actually opened is the Dishub DKI press announcement
  (reported, not regulation text):
  <https://dishub.jakarta.go.id/dekat-bersahabat-jauh-lebih-hemat-tarif-integrasi-transum-jakarta-rp250-per-kilometer-maksimal-rp10-000/>
- Mapping into `data/reference/fare_rules.csv` (all `verified=0`, provisional):
  - `mikrotrans` = Rp2,000, 180-minute window.
  - `transjakarta` = Rp5,000, 180-minute window (BRT / Non-BRT / Mikrotrans
    combination per the announcement).
  - `transjabodetabek` = Rp10,000, 180-minute window.
- **Reported-only details kept out of the CSV** (unverified against legal text):
  - The announcement excludes **Transbandara** from the Rp10,000
    Transjabodetabek figure.
  - A **Rp1 special fare on 1 January 2027 only**; broader implementation
    experienced from 2 January 2027 (used as provisional `valid_from`).
  - **Service order and transfer rules** (e.g. Transjakarta-then-Mikrotrans
    ordering, Mikrotrans-to-Mikrotrans transfers, exact 3-hour window
    start/end) are **not confirmed**; the announcement does not settle them.
- Until the regulation text is opened and an article cited, the app must label
  fares "announced fare; legal rule verification pending" or show fare unknown.

## 4. OpenStreetMap

**T02 verification (both pages opened 2026-12-28):**

- Project website: https://www.openstreetmap.org/
- Copyright and attribution: https://www.openstreetmap.org/copyright (accessed 2026-12-28)
- Tile usage policy: https://operations.osmfoundation.org/policies/tiles/ (accessed 2026-12-28)

Confirmed from the copyright page: OpenStreetMap data is open data licensed
under the **Open Database License (ODbL)** by the OpenStreetMap Foundation.
Required credit: show "© OpenStreetMap contributors" and make clear the data is
available under ODbL (link to the copyright page); adapted data must be shared
under the same license.

Confirmed from the tile usage policy (if `tile.openstreetmap.org` is used):
use `https://tile.openstreetmap.org/{z}/{x}/{y}.png`; show visible attribution;
send an identifying `User-Agent` (and a `Referer` from web pages); cache per
HTTP headers or at least 7 days; **no bulk download, prefetch, or offline tile
archives**. There is no SLA and access may be withdrawn without notice. For
offline or heavy use, self-host or use a provider that permits it.

Map tiles have a separate usage policy; do not assume that public tile servers
offer unlimited production use. The completeness of Jakarta pedestrian paths has
not been measured by this project.

## 5. Deferred or secondary sources
| Source | Potential use | Current decision |
| --- | --- | --- |
| Satu Data Jakarta | Possible aggregate ridership analysis | Not required for MVP. Check each dataset's license and access conditions before use. |
| Mobility Database / Transitland | Catalogue and historical feed comparison | Discovery aid only; not the primary source of the feed. |
| Community-maintained rail GTFS | Possible future rail expansion | Out of MVP; do not assume official status, completeness, freshness, or permission. |
| Transjakarta live app/private endpoints | Vehicle positions or live arrivals | Not approved. No scraping, private endpoint use, or reverse engineering. |

## 6. Data not available/approved for MVP
No verified reusable source has been established for real-time crowding/occupancy, historical reliability at route/trip level, live vehicle positions, or official service alerts. Do not manufacture these fields or imply they are available.

## 7. GTFS reference material
Use the current official GTFS Schedule Reference and Best Practices when implementing parsing:
- https://gtfs.org/documentation/schedule/reference/
- https://gtfs.org/documentation/schedule/schedule-best-practices/

Relevant points for this project:
- `frequencies.txt` is optional.
- `stop_times.txt` is required and may contain service times greater than 24:00:00.
- `transfers.txt` is optional and contains transfer rules that must be respected when present.
- The `exact_times` field distinguishes frequency-based service from a compressed schedule-based representation.

## 8. Required source metadata
For every downloaded/used dataset, record:
- publisher and dataset name;
- official source page and actual download URL;
- date/time accessed in Asia/Jakarta;
- file hash (SHA-256);
- license and required attribution;
- feed version/date if supplied;
- tables/fields used;
- transformations performed;
- known limitations and validation results.

## 9. Feed inspection checklist
T05/T06 must report at least:
1. Archive file list and encoding.
2. Required GTFS tables and required columns.
3. Record counts and duplicate primary IDs.
4. Null/missing values in required or conditionally required fields.
5. Foreign-key/reference integrity across agency, routes, trips, stops, stop_times, and calendar tables.
6. Date coverage from `calendar` and `calendar_dates`.
7. `frequencies` coverage and distribution of `exact_times` values, if the file exists.
8. `transfers` coverage and distribution of transfer types, if the file exists.
9. Time ordering and values above 24:00:00.
10. Coordinate range and likely outliers.
11. Route-shape and stop-coordinate plausibility.
12. Route/service categories supported by evidence, with unresolved categories kept as `unknown`.

Do not copy third-party feed counts into project documentation as though they were measured locally.
