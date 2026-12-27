# Data Sources and Data Governance

**Last reviewed:** 2026-12-27  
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
| License statement | “GTFS Static Transjakarta © 2026 oleh PT Transportasi Jakarta dilisensikan di bawah CC BY 4.0.” | Official statement checked |
| Direct archive URL | Must be copied from the official download action during T04; do not assume an endpoint from a third-party project | Unverified |
| Feed contents, counts, coverage, update frequency | To be measured after download | Unverified |
| Missing values and data quality | To be measured in T05/T06 | Unverified |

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

**Scope warning:** the MVP does not include MRT/LRT journeys, so it must not apply the integrated cross-mode formula to Transjakarta-only journeys. Do not implement the fare table as legally final until T02 checks the applicable official regulation and resolves edge cases, including time-window start/end, service combinations, and Transjabodetabek classification. The press announcement is official information but is not a substitute for reading the complete legal text.

## 4. OpenStreetMap
- Project website: https://www.openstreetmap.org/
- Copyright and attribution: https://www.openstreetmap.org/copyright
- Tile usage policy: https://operations.osmfoundation.org/policies/tiles/

OpenStreetMap data is distributed under the Open Database License (ODbL). Map tiles have a separate usage policy; do not assume that public tile servers offer unlimited production use. Display attribution and use a compliant tile provider. The completeness of Jakarta pedestrian paths has not been measured by this project.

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
