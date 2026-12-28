# Algorithm Design

**Status:** Proposed MVP design. Do not implement until GTFS EDA (T05) confirms the fields and service patterns that actually occur in the feed.

## 1. Design principles
- Use timetable information when a fixed schedule exists.
- Calculate the next feasible departure based on the passenger's current arrival time at a stop.
- Keep fixed-schedule trips distinct from headway-based service.
- Make uncertainty and assumptions visible.
- Generate a limited candidate set, then rank those candidates by preference. Do not claim that the result is the globally optimal journey for every preference.
- Never invent live arrivals, traffic, crowd levels, or reliability.

## 2. Time model
- User-selected departure times are local `Asia/Jakarta` datetimes.
- GTFS service times are integer seconds from the service-day start. Times above 24:00 are valid.
- Evaluate services using `calendar.txt` and `calendar_dates.txt`.
- Around midnight, check the relevant service date(s) so a 01:00 query can still connect to a trip represented as 25:00 on the previous service day. Add explicit tests for this behaviour.
- Do not convert `25:10:00` into `01:10:00` without retaining its service-day relationship.

## 3. Schedule types
### 3.1 Fixed scheduled trips
For trips without a matching `frequencies.txt` row:
1. Read the trip's ordered `stop_times`.
2. At the current stop and current arrival time, find the first departure that is not earlier than the passenger's arrival plus any applicable transfer minimum.
3. Continue along that trip to reachable downstream stops.
4. The waiting time is derived from the timetable. It is not a constant average headway.

### 3.2 Frequency-based trips
`frequencies.txt` is optional. When a trip has a frequency row:
- `exact_times=1`: treat it as a compressed schedule representation and derive the individual departure instances from `start_time`, `end_time`, and `headway_secs`.
- `exact_times=0` or empty: treat it as frequency-based service. The MVP may use an expected wait of `headway_secs / 2` as an explicit modelling assumption, with a possible wait interval from zero to one headway. Use stop-to-stop running-time offsets from the trip's first stop; do not treat the trip's `stop_times` clock values as literal departures for this frequency-based service.
- Multiple rows for the same trip must be checked for invalid/overlapping intervals.

If the feed uses a frequency pattern the implementation cannot correctly represent, report it as unsupported and do not fabricate a precise journey time.

## 4. Transfers
Preserve the full GTFS transfer row and apply the most specific applicable rule according to the GTFS specification. At minimum, tests must cover:
- `transfer_type=0`: recommended transfer;
- `transfer_type=1`: timed transfer;
- `transfer_type=2`: minimum transfer time;
- `transfer_type=3`: specified transfer is not possible.

Current GTFS also defines transfer types 4 and 5 for in-seat transfer behaviour. T05 must check whether these occur in the downloaded feed. If they do, the owner must approve a tested implementation or explicitly keep affected itineraries unsupported. Never silently interpret 4 or 5 as a normal walking transfer.

An explicit rule must not be bypassed by generating a generic proximity walking link for the same prohibited connection. The matching logic must respect nullable stop/route/trip-specific fields.

## 5. Graph and fastest-path search
Use a time-dependent transit graph. A useful beginner mental model is:
- A node represents the passenger being at a stop (plus any minimal transfer context needed for correct rules).
- A ride transition considers a particular trip/route leaving that stop at an eligible time.
- The transition's arrival time depends on the current arrival time because the passenger may need to wait for the next departure.
- Walking access/transfer/egress edges have non-negative estimated durations.

Use a priority queue (Python `heapq`) ordered by absolute arrival time for the fastest candidate. When relaxing an edge, compute the actual next feasible departure/arrival from the current label; do not store one static average wait on every schedule edge.

Before implementation, the owner and Kiro must write down the exact search state and prove with toy cases that keeping the selected label is safe for the supported transfer rules. If the feed requires non-FIFO or linked-trip behaviour that the simple search cannot represent, stop and revise the design rather than forcing Dijkstra onto it.

### Hand-calculated example
Assume a synthetic network, not real Transjakarta data:
- The passenger reaches Stop A at 08:02.
- Bus X leaves A at 08:05 and reaches B at 08:17.
- Bus Y leaves A at 08:10 and reaches B at 08:18.
- Walking from A to B is not offered as a transit journey.

The fastest arrival at B is Bus X (08:17), even though Bus Y departs later. The search must use the departure timetable and resulting arrival time, not simply choose the next trip with the earliest departure. A unit test should encode this example and its hand-calculated answer.

## 6. Access, transfer, and egress walking
Initial constants are hypotheses and must be tuned after inspection and user testing:
| Constant | Initial value | Meaning |
| --- | ---: | --- |
| Access/egress radius | 800 m | Maximum straight-line stop proximity to an origin/destination point, if map-point selection is later approved |
| Transfer candidate radius | 300 m | Radius for proposing a possible transfer link, subject to explicit GTFS rules |
| Walk detour factor | 1.3 | Multiplier applied to straight-line distance; not a street route |
| Walking speed | 80 m/min | Provisional estimate, to be tested |

Distance calculation: `estimated_walk_m = haversine_m * detour_factor`. Label it “estimated walking distance”; do not display as actual pedestrian-network distance. A future street-network solution needs a separately approved data source and license review.

## 7. Candidate generation
1. Run the time-dependent fastest search.
2. Add candidate searches that exclude one route used by the fastest journey, one route at a time, up to a documented search limit.
3. Optionally add a constrained Mikrotrans-only candidate only if service categories have been verified.
4. Remove journeys with identical leg signatures.
5. Remove journeys that are strictly dominated on known dimensions (duration, transfers, walking, and fare where both fares are known).
6. Keep up to three distinct candidates for display.

This is a practical heuristic, not a complete k-shortest-path algorithm. It may miss journeys that do not differ by excluding a route from the first candidate. The UI and README must not call the list exhaustive.

## 8. Preference ranking
All preferences rank the same generated candidate set.

Let `T_min` be the smallest expected duration among candidates.

| Preference | Ordering rule |
| --- | --- |
| Fastest | Expected duration, then transfers, then estimated walking distance |
| Fewer transfers | First candidates with duration <= `T_min + 15 minutes`, ordered by transfers then duration; remaining candidates follow by duration |
| Less walking | Estimated walking distance, then duration |
| Cheapest | Among candidates with verified/usable fare and duration <= `T_min + 15 minutes`, order by fare then duration; candidates with unknown fare are not described as cheapest |

The 15-minute threshold is a product assumption, not a transit standard. Validate it in T01 and expose it in configuration.

## 9. Duration and uncertainty
- Fixed schedule: elapsed duration is calculated from the scheduled departure and arrival times. It remains a scheduled estimate, not a live prediction.
- Frequency-based service: expected wait may be approximated as half the headway. A simple range may use zero to one headway for each affected boarding, but the UI must explain that this is a modelling range, not a statistical confidence interval.
- Walking duration is estimated using the provisional walking speed.
- Do not add traffic delays or crowding penalties without a verified source.

## 10. Fare rules — provisional until T02
The official Dishub announcement dated 26 December 2026 describes:
- Transjakarta BRT/Non-BRT/Mikrotrans combinations: up to Rp5,000 for up to three hours.
- Mikrotrans-only without changing service: Rp2,000 for up to three hours.
- Transjabodetabek excluding Transbandara: Rp10,000 for up to three hours.
- Broader integrated Transjakarta + MRT/LRT fare: Rp2,500 + Rp250/km, capped at Rp10,000 for up to three hours. **This is outside the MVP** because rail modes are not included.
- The announcement says the Rp1 special fare remains on 1 January 2027 and the broader implementation is experienced from 2 January 2027.

Official announcement: https://dishub.jakarta.go.id/dekat-bersahabat-jauh-lebih-hemat-tarif-integrasi-transum-jakarta-rp250-per-kilometer-maksimal-rp10-000/

Do not assume every exact fare rule is settled by the announcement. Legal fare verification is an open follow-up: recheck it before T10 (fare engine) and again before T14 (release), reading the applicable official legal text and documenting unresolved edge cases. Until that is done, store the policy as provisional and show a clear “announced fare; legal rule verification pending” label, or show fare as unknown if the case cannot be mapped safely.

**T02 status (2026-12-28):** fare values live in `data/reference/fare_rules.csv`
with categories `mikrotrans` (Rp2,000), `transjakarta` (Rp5,000), and
`transjabodetabek` (Rp10,000), each with a 180-minute window. Every row has
`verified=0`. Pergub DKI Jakarta No. 31/2026 could not be opened or confirmed on
the JDIH site on 2026-12-28, so no article is cited and nothing is legally
verified. The only source opened is the Dishub press announcement (reported,
not regulation text). Transbandara exclusion, the 1 January 2027 Rp1 special
fare, and service-order/transfer rules remain unconfirmed; see
`docs/DATA_SOURCES.md` section 3.1. The fare engine (T10) must not treat any
row as legally final while `verified=0`.

Do not infer route category from a route ID/name. If any leg is `unknown`, fare is unknown. Do not apply the integrated MRT/LRT formula to a Transjakarta-only route.

## 11. Explanations
Compare the first and second candidate using calculated values:
- duration difference in minutes;
- transfer difference;
- estimated walking distance difference in metres;
- fare difference only when both fare values are sufficiently verified.

State gains and costs. If only one candidate exists, say there is no alternative found in the current search. Avoid unqualified phrases such as “best route”, “guaranteed fastest”, or “accurate prediction”.

## 12. Evaluation plan
1. Unit tests on synthetic GTFS fixtures with hand-calculated expected results.
2. At least nine routing cases: direct trip, one transfer, walking transfer, fixed schedule wait, frequency-based wait, prohibited transfer, inactive service, after-midnight service, and no route.
3. Compare 30 origin/destination/time samples with official Transjakarta information and other journey planners for feasibility, not as unquestioned ground truth.
4. Record candidate-generation misses and unsupported feed patterns.
5. Sensitivity-check the 15-minute threshold and walking assumptions.
6. Conduct task-based tests with at least five users.
7. Ride a small sample of routes only if practical; report date, sample count, and actual versus scheduled results.
