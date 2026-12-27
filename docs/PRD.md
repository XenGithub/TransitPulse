# Product Requirements Document (PRD)

**Version:** 1.1 — Draft for owner review  
**Last updated:** 2026-12-27  
**Status:** Not approved. Requirements may change after discovery and data inspection.

## 1. Product positioning
TransitPulse is an explainable comparison tool for Transjakarta journeys. It presents a small set of journey candidates and explains the practical trade-offs between them. It is not a replacement for official operator information or turn-by-turn navigation.

## 2. Problem hypothesis
Commuters may see multiple journey options but still have difficulty understanding why one option may suit them better than another, especially when comparing scheduled duration, transfers, walking, and fare.

This is a **hypothesis**, not a proven market gap. Task T01 must test it through interviews and first-hand use of existing applications. Re-scope the project if users do not report this problem or if existing products already solve it adequately.

## 3. Target users and priority
| Persona (illustrative, not interview evidence) | Context | Likely decision factors |
| --- | --- | --- |
| University student | Repeats a campus commute | Fare, predictable arrival, walking |
| Daily office commuter | Travels at a regular time | Arrival time, transfers, waiting |
| Occasional rider | Less familiar with the network | Clear stop/route information, simple transfer explanation |

**Primary group:** daily Transjakarta commuters, including students and office commuters. Persona names in earlier drafts were illustrative; do not present them as actual research participants.

## 4. MVP scope
### Included, subject to data validation
- Transjakarta services represented in the official GTFS feed that has been downloaded and inspected.
- Stop search and origin/destination selection by stop.
- Up to three distinct candidate journeys when the candidate-generation process finds them.
- Comparison of scheduled or explicitly estimated duration, number of transfers, estimated walking distance, and fare when the fare calculation is supported by verified rules and reliable route classification.
- Preference ordering: fastest, fewer transfers, less walking, and cheapest.
- Plain-language explanation of the leading candidate versus the next available candidate.
- Explorer map for stops, routes, and available route shapes.
- Visible source, feed version/download date, and estimate limitations.

### Deferred until evidence and data are available
- MRT Jakarta, LRT Jakarta, KRL, and cross-operator integrated journeys.
- Live vehicle positions, live arrivals, traffic-aware times, and service alerts.
- Crowd/occupancy information and reliability scores.
- Street-network walking routes. Straight-line distance multiplied by a configurable detour factor is only an estimate and must be labelled as such.
- User accounts, payment, ticketing, and Machine Learning.

## 5. Functional requirements
| ID | Requirement | Priority | Notes |
| --- | --- | --- | --- |
| FR-01 | Download the official GTFS archive and record retrieval timestamp, source URL, and SHA-256 | Must | Do not hard-code an unverified endpoint; confirm the official download link in T04. |
| FR-02 | Inspect and validate GTFS files before transformation | Must | Produce a quality report; do not silently repair source data. |
| FR-03 | Search stop names case-insensitively with partial matching | Must | Show a clear no-match state. |
| FR-04 | Select an origin and destination by stop or map point | Must | A map point is connected to nearby stops using a clearly labelled straight-line proximity estimate. |
| FR-05 | Find a fastest candidate or show a clear no-route result | Must | Account for service calendars and departure time. |
| FR-06 | Show up to three distinct candidate journeys | Must | Fewer than three is acceptable; do not fabricate alternatives. |
| FR-07 | Display duration, transfers, estimated walking distance, and fare when supported | Must | Unknown fare must be labelled unknown, not estimated from guesswork. |
| FR-08 | Rank candidates by the selected preference | Must | Ranking applies to the generated candidate set, not all mathematically possible journeys. |
| FR-09 | Explain material differences between the top two candidates | Must | Use computed values; state when there is no second candidate. |
| FR-10 | Apply fare rules by travel date and service category | Conditional Must | Enable only after T02 verifies official rules and T05 confirms category mapping. |
| FR-11 | Explore stops, nearby stops, route shapes, and routes serving a selected stop | Must | Nearby-stop results use stop coordinates and a disclosed radius/distance method. |
| FR-12 | Show source, feed version/date, and assumptions | Must | Always visible in an appropriate information area. |
| FR-13 | Start a Planner search from a selected Explorer stop | Should | Can be implemented after the basic pages work. |
| FR-14 | Select departure date and time | Should | Use Asia/Jakarta local time. |
| FR-15 | Open a walking leg in an external map service | Could | Optional; must not imply TransitPulse provides street navigation. |

## 6. Ranking behaviour
- **Fastest:** sort candidate journeys by expected/ scheduled elapsed duration.
- **Fewer transfers:** among candidates no more than 15 minutes slower than the fastest candidate, prefer fewer transfers, then shorter duration. Place candidates outside that time window after the eligible group.
- **Less walking:** prefer lower estimated walking distance, then shorter duration. The UI must identify walking distance as an estimate when it is not based on a pedestrian network.
- **Cheapest:** among candidates no more than 15 minutes slower than the fastest candidate and with a verified fare, prefer lower fare, then shorter duration. Candidates with unknown fare cannot be labelled cheapest; show them separately or after fare-known candidates.

The exact ranking rules are provisional and must be confirmed by owner review. The generated candidate list is heuristic and may not contain the globally optimal journey for every preference.

## 7. Non-functional requirements
| Area | Requirement |
| --- | --- |
| Performance | Target route query under 3 seconds on the owner's laptop with a prebuilt database; measure and report actual results. |
| Correctness | Use toy GTFS fixtures with hand-calculated expected routes and times. |
| Reproducibility | Rebuild the processed database from a recorded raw feed using documented commands. |
| Transparency | Label scheduled data and estimates; never imply live status. |
| Privacy | Do not persist location history or personal user data. |
| Security | No secrets or private credentials in repository or Git history. |
| Usability | Usable at phone width; do not convey meaning through colour alone. |
| Licensing | Provide Transjakarta and OpenStreetMap attribution as applicable. |
| Maintainability | Core modules do not import Streamlit; typed functions and tests are required. |

## 8. User stories and acceptance criteria
| ID | User story | Acceptance criteria |
| --- | --- | --- |
| US-01 | Compare options | For a connected OD pair, show up to three distinct journeys; duplicates are removed. |
| US-02 | Understand the fastest option | The top candidate has the lowest calculated elapsed duration among the candidates returned by the search. |
| US-03 | Prefer fewer transfers | Candidates within the 15-minute eligibility window are ordered by transfer count, then duration. |
| US-04 | Understand why a journey is suggested | Explanation reports at least one meaningful difference in minutes, transfers, metres, or verified rupiah where such a difference exists. |
| US-05 | Understand uncertainty | Frequency-based estimates show their method and are labelled scheduled/estimated, not live. |
| US-06 | Find a nearby stop | After the user selects a map point (or explicitly shares a location), show stops within the configured radius with estimated straight-line distance; do not store location history. |
| US-07 | Plan from an Explorer stop | Selecting “Use as origin/destination” fills the corresponding Planner field. |
| US-08 | Understand failures | Outside coverage, no active service, missing schedule data, and unknown fare each have distinct explanatory states. |

## 9. Success measures — targets, not achieved results
- At least 90% of 30 manually reviewed reference journeys are judged feasible.
- At least 4 of 5 test users can explain why the top candidate was shown first.
- Route query target under 3 seconds on the documented test machine and dataset.

Report actual sample sizes, failures, and test conditions. Do not claim success until the tests have been run.

## 10. Discovery gate
Before implementing the full routing engine, complete 5–8 anonymised commuter interviews and compare existing applications on the same sample trips. If the problem hypothesis is not supported, revise the PRD before T09.

## 11. Open assumptions and risks
- The official feed is accessible, reusable, and sufficiently current.
- Service calendars, stop times, frequencies, transfers, and route shapes are complete enough for the intended MVP.
- Route IDs can be classified into service categories from evidence rather than guessed from route names.
- Straight-line distance multiplied by a detour factor is a poor substitute for a real walk network; display it only as an estimate.
- The fare announcement may not resolve every fare edge case; use legal text and explicit policy sources before marking rules verified.
- Candidate generation by route exclusion is incomplete by design; do not present its output as exhaustive.
- Owner availability is estimated at 8–10 hours per week and must be reviewed.

## 12. Clarifications for this handoff
1. `frequencies.txt` is optional in GTFS. Trips without a frequency record may use fixed `stop_times.txt`; do not raise an error merely because a trip has no frequency row.
2. Frequency-based service (`exact_times=0`) and compressed schedule-based service (`exact_times=1`) must be treated differently.
3. Routing must evaluate the next feasible scheduled departure relative to the current arrival time. A static average wait cannot replace a timetable for fixed-schedule trips.
4. Explicit `transfers.txt` rules must be preserved. Do not add a generic walking transfer if it contradicts an applicable explicit transfer restriction.
5. Fares announced by Dishub for 2027 are not permission to implement every intermodal combination. The MVP excludes MRT/LRT/KRL, and exact fare edge cases remain subject to T02 verification.
6. This PRD is a draft; the owner has not approved it yet.

## 13. Change control
The owner approves changes to this document. Agents must propose changes with rationale and affected requirements before editing it.
