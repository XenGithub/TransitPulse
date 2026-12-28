# Attribution

> **Status (updated in T02, 2026-12-28).** GTFS and OpenStreetMap entries below
> were confirmed from official pages opened on 2026-12-28. Fare rules remain
> provisional and legally unverified; see `docs/DATA_SOURCES.md`. The GTFS feed
> itself has not been downloaded yet (that is T04).

## Transit data (Transjakarta GTFS)

The official Transjakarta PPID "Informasi Berkala" page, section H, states:

> "Data layanan Transjakarta yang beroperasi dalam format terstandar GTFS.
> Pembuatan dan pemeliharaan data didukung oleh sistem Arcadis IBI Group's
> Transit-data-tools. GTFS Static Transjakarta © 2026 oleh PT Transportasi
> Jakarta dilisensikan di bawah CC BY 4.0."

- Publisher: PT Transportasi Jakarta
- License: Creative Commons Attribution 4.0 International (CC BY 4.0)
- License deed: <https://creativecommons.org/licenses/by/4.0/>
- Official information page: <https://ppid.transjakarta.co.id/informasi/berkala> (accessed 2026-12-28)
- Download action: an "Unduh" link in section H of the PPID page above. The
  resolved direct archive URL is **not yet recorded**; it is confirmed and
  captured in T04 before downloading.
- Required attribution notice (to display in the app):
  "GTFS Static Transjakarta © 2026 PT Transportasi Jakarta, CC BY 4.0. Data processed by TransitPulse."
- CC BY 4.0 requires: credit the creator, link the license, and indicate if
  changes were made. Any processed/derived data must state that it was modified.

## Map data (OpenStreetMap)

- OpenStreetMap data is licensed under the Open Database License (ODbL) by the
  OpenStreetMap Foundation.
- Copyright page: <https://www.openstreetmap.org/copyright> (accessed 2026-12-28)
- Required credit: display "© OpenStreetMap contributors" and make clear the
  data is available under the Open Database License (link to the copyright page
  above). Derived/adapted data must be shared under the same license.
- Required attribution notice (to display in the app): "© OpenStreetMap contributors".

## Map tiles (OpenStreetMap standard tile server)

- Tile Usage Policy: <https://operations.osmfoundation.org/policies/tiles/> (accessed 2026-12-28)
- Key conditions if `tile.openstreetmap.org` is used:
  - Use `https://tile.openstreetmap.org/{z}/{x}/{y}.png`.
  - Show visible "© OpenStreetMap contributors" attribution; do not hide it.
  - Send a valid, identifying `User-Agent`; websites must send a `Referer`.
  - Cache per HTTP headers (or at least 7 days).
  - No bulk download / prefetch / offline tile archives.
- No SLA; access may be withdrawn without notice. For heavier or offline use,
  self-host or use a provider that permits it.

## Notes

This project is an independent student portfolio project and is not affiliated
with PT Transportasi Jakarta or the Jakarta Provincial Government. Fare figures
shown anywhere in this project are provisional announcements and are not legally
verified (see `docs/DATA_SOURCES.md`).
