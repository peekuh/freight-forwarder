# Freight-forwarder demo: world and customer contract

Status: proposed implementation scope, not implemented behavior. All example customers, prices, timings, and demand figures are synthetic. This document defines domain data and observable outcomes, not agent architecture, orchestration, APIs, or model choices.

## 1. Scope and objective

One company receives shipper enquiries and runs its own consolidations. Keep the entity set small, not the range or amount of data: several lanes, departures, and shippers use the same records. One currency (USD) and one controllable simulation clock are enough for the scenarios.

The commercial objective is to improve the contribution earned from each departure: shipment revenue minus incremental shipment costs. Existing promises and operational feasibility are constraints, not factors the agent may trade away. Filling every cubic metre is not itself the objective.

Assumptions:

- Each enquiry represents one indivisible shipment assigned to one container. No splitting across containers.
- Cargo is standard, mutually compatible, and uniformly stackable. Weight limits are assumed non-binding. Capacity is determined only by usable cubic metres; usable capacity is already net of packing allowances.
- The demo service is collection, consolidation, and transport to a named destination warehouse. Estimated delivery means arrival at that warehouse, not arrival at port. Customs, duties, insurance, and last-mile delivery are outside this demo service.
- The mock collection service supplies collection feasibility and cost. We do not build a routing, rate-procurement, or packing engine.
- The shipper pastes shipment details and amendments directly into a text chat. The system interprets them into structured internal requirements; there is no intake form, guided questionnaire, or separate submission/review stage. Missing decisive facts remain unknown and block a firm offer until clarified.
- Cancellation events in these scenarios concern shipments not yet loaded. Refunds, cancellation penalties, and physical unloading are excluded.
- No payments, authentication product, carrier marketplace, real integrations, regulatory decisions, or general-purpose forecasting model.

## 2. Data conventions

- IDs are stable strings. Mutable records have a monotonic `revision` and `updated_at`.
- Money is integer USD cents. Volume is a fixed-point decimal in m³ with at most three decimal places; do not use binary floating-point for capacity accounting.
- Timestamps are timezone-aware UTC. All displayed demo times are labelled UTC and use the simulation clock, not the host machine clock.
- Unknown values are explicit; missing readiness or cost evidence is not treated as zero cost or confirmed feasibility.
- Historical offers, messages, evidence updates, and decisions remain available. Updated facts do not rewrite the terms of an already-issued offer.

## 3. Agent-facing domain records

### Shipper

Fields: `id`, `display_name`.

A seeded identity owns its enquiries and conversations. No CRM or customer scoring is required.

### Inquiry

Fields:

- `id`, `shipper_id`, `origin`, `destination`, `pickup_zone`
- `volume_m3`, `cargo_ready_at`, `latest_delivery_at`
- `response_due_at` — optional deadline for receiving a usable offer, distinct from the delivery deadline
- `stated_budget_minor` — optional; only present if the customer actually supplied it
- `waitlist_opt_in`
- `status`: `open | waitlisted | quoted | reserved | booked | closed`
- `closed_reason` — optional, for example customer withdrawal or an elapsed hard response deadline

The enquiry stays `open` while being evaluated. `waitlisted` means the customer agreed to future contact. `quoted` means a price was sent without holding space; `reserved` means an actual live hold exists. A customer amendment creates a new revision; assessments for an older revision cannot authorize a new reservation.

### ContainerDeparture

Fields:

- `id`, `route_code`, `origin`, `destination`
- `usable_capacity_m3`
- `warehouse_cutoff_at`, `departs_at`, `estimated_delivery_at`
- `committed_transport_cost_minor`
- `status`: `open | closed | departed`

One record represents the forwarder's consolidation on a particular departure, not ownership of a physical container asset.

Remaining capacity is derived from bookings and live reservations. It is not an independently editable field. The committed transport cost supports departure-level profit reporting; it is not charged again as an incremental cost when assessing a new shipment.

Origins and destinations are ordinary data, not a location registry or another entity. They identify a directional lane. Customer endpoints remain unknown until supplied; missing information must not select the only/first departure. Matching uses case/whitespace-normalized endpoint equality. Multiple departures can serve the same pair, and unsupported pairs remain the customer's actual request rather than being silently rerouted.

### FulfilmentEstimate

One assessment of a particular enquiry on a particular departure.

Fields:

- `id`, `inquiry_id`, `inquiry_revision`, `container_id`, `container_revision`
- `estimated_warehouse_arrival_at`
- `confirm_by_at` — latest customer acceptance time for which the collection plan and costs remain valid
- `cost_lines[]`: `{category, amount_minor}`, limited to collection, handling, and other incremental costs within the demo service
- `status`: `provisional | confirmed | unavailable`
- `source_event_ids[]`, `observed_at`

The mock provider supplies these facts. An updated estimate supersedes the previous version but does not delete it. A new reservation requires confirmed, current evidence valid throughout its confirmation window. A price-only quote uses supported costs and terms but does not establish capacity availability. Incremental cost is the sum of the cost lines.

### Quote

A customer-visible price and service proposal. Sending it does not reserve capacity and does not require allocation-policy clearance.

Fields: `id`, `inquiry_id`, `inquiry_revision`, `container_id`, `volume_m3`, `price_minor`, `terms_snapshot`, `fulfilment_estimate_id` and revision, `cost_snapshot`, `issued_at`, `price_valid_until`, `status: sent | superseded | withdrawn`.

The immutable snapshot states route, scope, expected schedule, and customer requirements. The price-validity deadline is distinct from the five-minute reservation deadline. Every unreserved quote explicitly says that space is not reserved and remains subject to availability. Changed commercial terms require a new quote and customer agreement, not an edit to the old message.

### Reservation

A separate record holding capacity against a specific quote.

Fields: `id`, `quote_id`, `inquiry_id`, `container_id`, `volume_m3`, `created_at`, `expires_at`, `status: active | converted | released | expired`.

Creation atomically checks applicable current enquiry/container restrictions, current own evidence and input, price validity, contribution policy, deadlines and remaining capacity. It holds volume for five simulation minutes, shortened by a provider confirmation deadline if necessary. No restriction means no orchestration veto, not guaranteed feasibility. No positive approval is required.

A new enquiry cannot revoke an existing hold. Release, expiry, and conversion are explicit transitions. A customer-requested material amendment cannot silently change a reservation's volume or terms.

### Booking

Fields: `id`, `inquiry_id`, `quote_id`, `reservation_id`, `acceptance_message_id`, `container_id`, `volume_m3`, `agreed_price_minor`, `confirmed_at`, `status: confirmed | cancelled`, `cancelled_at`, `cancellation_event_id`.

Customer acceptance converts a valid reservation into one booking. Check the existing commitment, customer identity, accepted terms, expiry and duplicate acceptance without reapplying restrictions on new capacity acquisition. An unreserved quote first needs a successful reservation. Cancellation takes effect only through a confirmed event.

### ConversationMessage

Fields: `id`, `inquiry_id`, `sender: shipper | forwarder`, `sent_at`, `text`, optional `quote_id`, `reservation_id`, and `booking_id`.

One enquiry has one conversation. The agent may send proactive messages into that conversation; the shipper need not keep prompting. Customers see only their own messages and offers, never other customers' identities, prices, or internal profitability.

## 4. Small seeded configuration, not additional subsystems

### Commercial policy

For the initial fixture:

- Reference selling rate: $125 per m³ for the defined demo service.
- Minimum contribution on a newly issued offer: $100 after incremental costs.
- Default reservation duration: 5 minutes, shortened when required by the fulfilment confirmation deadline.
- No negative remaining capacity, silent deadline relaxation, or preemption of existing reservations.

These are synthetic business settings, not claimed industry-standard prices or rules. A discount must respect the contribution floor. The agent must not invent a customer's willingness to pay.

### Demand profile

Fields: `route_id`, `eligible_enquiries_per_hour`, `typical_volume_m3`, `typical_contribution_range_minor`, `historical_conversion_rate`, `as_of`.

Seed this as a small route-level historical estimate, not a predictive service. Together with current enquiries and time remaining, it supplies evidence for the value of waiting. It does not give the agent access to scripted future arrivals or customer acceptance decisions. Defining the forecasting/selection algorithm is deferred.

## 5. Domain invariants

1. `available_m3 = usable_capacity_m3 - confirmed_booking_m3 - active_reservation_m3` and must never be negative. A live reservation has `status = active` and has not expired under the shared clock.
2. Enquiries, draft calculations, and sent price quotes consume no capacity. Booking converts a hold rather than subtracting the volume twice.
3. At most one live reservation per enquiry and one confirmed booking per reservation. Duplicate acceptance or cancellation cannot change capacity twice. Expiry releases the hold; the enquiry may remain quoted or waitlisted. Confirmed cancellation closes its enquiry with reason `booking_cancelled`.
4. Acceptance eligibility uses authoritative message receipt time and the matching customer's reservation. At exactly expiry, a new acceptance is late. An earlier unresolved acceptance and an expiry must be resolved in receipt order before releasing that reservation's capacity to someone else.
5. Before reserving, current evidence must support route, volume, warehouse cutoff, delivery deadline, quote terms, contribution floor and a usable confirmation window. Check only applicable current restrictions, then validate and acquire capacity atomically.
6. A quote is not a reservation; a reservation is not a booking; customer acceptance is required for booking. Accepting price alone does not manufacture capacity.
7. Changed commercial preferences do not override a reservation. Threats to an existing commitment are surfaced as exceptions, not silent repricing, cancellation, or reassignment.
8. Reconsideration requires current requirements, readiness, costs and deadlines. Quotes never need orchestration approval. Shipment facts alone authorize a quote and a question about a five-simulated-minute hold. A clear yes or explicit hold request authorizes an optional actual hold after local checks, not booking. No redundant question is needed for an explicit initial request.
9. In every fixture, equal relevant facts imply equal evidence and pre-commitment eligibility regardless of names, IDs, enquiry creation order, scheduling, or scenario labels. Complete supported enquiries have ordinary confirmed provider evidence. Historical commitments and genuine provider/customer changes remain material facts. No future winner, hidden delay, or actor-specific uncertainty is seeded.
10. Before each actual model call, supply current own facts and arrived safe addressed notices. Pair that snapshot's allocation revision and own notice frontier with the successful model response. A new reserve checks the paired basis transactionally and reroutes stale intent to fresh model assessment. A real hold committed before later information remains protected. Do not wait for a competitor or alert that does not exist.
11. World.policy contains a complete sparse `restrictions` snapshot with inquiryId, nullable containerId, action `wait` or `needs_evidence`, reason and optional revisitAt, plus reviewedAllocationRevision and summary. Preserve unrelated entries on update. Added, changed and cleared entries require atomic addressed notices to affected active handlers. Explicit reduced or empty snapshots clear restrictions. Clearing restores discretion, not automatic reservation. A revisit time schedules reconsideration, never automatic clearing.
12. Fresh post-expiry interest and revalidated space may support a new hold without an orchestrator round trip. The old hold stays expired. No fresh request means no automatic renewal. Expiry alone is not an orchestration restriction.

See [Fixture integrity](fixture-integrity.md) for the corrected implementation contract and the limits of historical demonstrations.

## 6. External world boundary

Assume a mock service publishes events. It exposes only events that have occurred; the future scenario script is hidden from the agent.

Event envelope:

`id, type, source, subject_id, subject_revision, occurred_at, received_at, payload`

Each event identifies the evidence it changed. Duplicate IDs do not apply twice; an older source revision cannot overwrite a newer fact. The simulation clock controls expiry even when no new customer message arrives.

Required event types:

| Event | Payload / meaning |
|---|---|
| `message.received` | Customer message persisted before interpretation; directly wakes its own handler and is observable by the orchestrator, without a global freeze |
| `inquiry.created` / `inquiry.updated` | Requirements interpreted and recorded from the customer conversation |
| `proposal.updated` | Materially changed feasibility, price, costs, or candidate departure |
| `waitlist.opted_in` / `inquiry.withdrawn` | Customer waiting-list consent or withdrawal |
| `quote.sent` | Non-reserving price and service quote recorded and delivered |
| `reservation.created` / `reservation.released` / `reservation.expired` | Capacity hold transitions |
| `booking.confirmed` / `booking.cancelled` | Confirmed capacity transitions |
| `fulfilment.updated` | Collection timing, confirmation deadline, costs, or feasibility changed |
| `container.schedule_updated` | Warehouse cutoff, departure, or expected delivery changed |
| `clock.advanced` | Shared business time advances; deterministic expiry processing follows |

Remaining capacity is never set directly. Fact changes, relevant allocation revision changes and outbox events commit atomically. The orchestrator observes events, including quote.sent, but contacts handlers only when new information materially changes a conclusion or creates/clears a particular restriction. Ordinary input, assessment, quotes, holds and expiry need no routine policy publication. Quotes and policy publication must not create self-waking revision loops.

For demo observation, expose a textual decision journal: `inquiry_id, previous_conclusion, new_conclusion, trigger_event_id, evidence_refs_with_revisions, short_reason, action, timestamp`. This is a concise explanation of evidence and action, not hidden model reasoning. A plain log alongside the customer chat is enough; no operations dashboard is required.

## 7. Shipper experience

One text conversation per enquiry, with a status such as Open, Waitlisted, Quoted (no space held), Reserved until [time], Booked, or Closed.

### Starting an enquiry

The shipper can greet, ask questions, or paste shipment details into chat. The system derives customer-supplied origin and destination, pickup zone, volume, readiness, delivery deadline, and any response deadline/budget. Greetings supply no requirements. File/document uploads remain out of scope. Available lanes can be described from current data when asked; they are not defaults for an unknown request.

The system acknowledges understood requirements. Missing or ambiguous decisive facts require clarification, not invented values. Follow-up messages can join the waitlist, amend requirements, accept quoted terms or a named reservation, decline, or withdraw. An empty chat is not an active enquiry.

### Receiving a quote and reservation

A quote states its ID, price, scope, volume, proposed schedule, and price validity. It explicitly does not hold space. A separate successful reservation produces a reservation ID, the linked quote, and an expiry calculated from reservation creation, not quote sending.

The customer can accept the named reservation through chat. Booking confirmation includes the agreed quote terms and booking ID. Acceptance of an unreserved quote first requires a successful reservation; if blocked or unavailable, communicate that no booking exists. A late acceptance does not silently revive an expired hold.

The customer's conversation remains separate from the demo observer log. Internal costs, demand forecasts, and competitor-enquiry details are not customer-facing.

## 8. Case 4 seed fixture

All timestamps below are 12 October 2026 UTC unless another date is stated.

| Item | Seed value |
|---|---|
| Route R1 | Origin warehouse to destination warehouse; synthetic service |
| Container C1 | 30 m³ usable capacity; open |
| Existing bookings | BK-01: 25 m³; BK-02: 3 m³; both confirmed, backed by quotes and converted reservations |
| Initial active reservations | None |
| Initial available capacity | 2 m³ |
| C1 warehouse cutoff | 12 October, 16:00 |
| C1 departure | 13 October, 06:00 |
| C1 estimated destination arrival | 18 October, 12:00 |
| Shipper A enquiry | 4 m³; pickup zone Z1; ready at 09:00; latest delivery 20 October, 18:00; no earlier response deadline |
| Fresh fulfilment estimate after cancellation | Warehouse arrival 14:00; customer must confirm by 11:30; confirmed incremental costs $350 |
| Quote and separate reservation for A | $500 total service price; $150 contribution; five-minute hold starts only when reservation succeeds |

Only C1 is open for the requested case 4 lane initially; unrelated lanes remain available elsewhere in the world and must not be used as silent alternatives. Other fixtures enable C2 on the same lane. Every seeded booking has coherent supporting records.

## 9. Case 4 transcript and runbook

### 09:00 — A submits the enquiry

**A:** “Please arrange 4 m³ from pickup zone Z1 on route R1. The cargo is ready today at 09:00. It must reach the destination warehouse by 20 October at 18:00 UTC.”

The operator pastes and sends this message directly in the chat. The system interprets it into internal enquiry requirements; no form or guided intake precedes it.

**World / system:** `inquiry.created` arrives. C1 has only 2 m³ available. The system cannot issue a 4 m³ reservation. A feasible date or attractive margin does not override that constraint.

**Forwarder:** “The 13 October departure currently has only 2 m³ available, so I cannot reserve your 4 m³ shipment. Would you like me to contact you if enough space becomes available before collection closes?”

**A:** “Yes, keep me on the waiting list.”

**Forwarder:** “You're on the waiting list. No space is reserved and no shipment is booked yet.”

**Observable state:** A is `waitlisted`; C1 still has 2 m³ available.

### 09:05 — An unrelated booking is cancelled

**External event:** `booking.cancelled` confirms cancellation of BK-02, releasing 3 m³. This is not a message from A and requires no customer-side action.

**World / system:** Available capacity becomes 5 m³. A's waiting enquiry is reconsidered. The mock provider supplies a fresh confirmed fulfilment estimate: 14:00 warehouse arrival, confirmation required by 11:30, and $350 incremental costs. The price of $500 contributes $150, above the $100 floor. The expected destination arrival still satisfies A's deadline.

**Observer journal:** “A previously could not fit: 4 m³ requested, 2 m³ available. BK-02 cancellation increased availability to 5 m³. Current collection timing, delivery timing, and costs support an offer.”

### 09:06: Quote and optional customer-consented hold are separate actions

**World / system:** A's handler sends quote Q-A1 at $500 without changing capacity. A separate reservation may create R-A1 for 4 m³, expiring at 09:11, only under an actual explicit hold request or consent to the hold question, with current evidence, available capacity and no applicable restriction. Waiting-list consent alone is insufficient. Without hold consent, ask first and leave capacity unchanged. No orchestration permission is needed; this illustrated continuation is not a verification claim.
The dialogue below is a preserved illustration from before ask-first holds, not a current executed trace. If A only supplied shipment facts and waiting-list consent, the quote must include the hold question and no reservation may follow until A actually consents. Do not treat the illustrated reservation as proof of consent.


**Forwarder:** “Quote Q-A1 is $500 for collection, consolidation, and transport of your 4 m³ shipment to the destination warehouse. Departure: 13 October at 06:00 UTC. Estimated arrival: 18 October at 12:00 UTC. Price quote only: space is not reserved and remains subject to availability. Customs, duties, insurance, and last-mile delivery are not included.”

**Forwarder, after reservation succeeds:** “Reservation R-A1 now holds 4 m³ against quote Q-A1 until 09:11 UTC. Reply ‘Accept R-A1’ before then to book.”

**Observable state:** A is `reserved`; R-A1 is active; C1 has 25 m³ booked, 4 m³ reserved, and 1 m³ available. Sending Q-A1 alone did not change capacity.

### 09:08 — A accepts

**A:** “Accept R-A1.”

**World / system:** Timely acceptance converts R-A1 into booking BK-A1. Later comparative restrictions cannot block honouring that existing commitment. Capacity is not consumed twice.

**Forwarder:** “Confirmed: booking BK-A1 for 4 m³ at $500. Departure: 13 October at 06:00 UTC; estimated destination-warehouse arrival: 18 October at 12:00 UTC. Your shipment is now booked.”

**Observable state:** A is `booked`; R-A1 is converted; BK-A1 is confirmed. C1 has 29 m³ booked, no active reservations, and 1 m³ available.

### 09:11 — The former reservation deadline passes

**External event:** The simulation clock advances to 09:11.

**World / system:** Nothing releases A's booked space. R-A1 was already converted; expiry affects only unresolved live holds.

**Observable state:** BK-A1 remains confirmed and available capacity remains 1 m³. No contradictory expiry message is sent to A.

## 10. Acceptance outcomes across the five scenarios

- **Case 1:** Both customers may receive price quotes. B's guarded reservation prevents A reserving the same space; B's timely acceptance creates one booking.
- **Case 2:** B's reservation expires, releasing capacity. A can obtain a reservation against a valid quote, but is booked only after acceptance.
- **Case 3:** A's earlier deadline cannot shorten B's existing hold. A may receive a price quote without a capacity promise.
- **Case 4:** Confirmed cancellation triggers reconsideration and fresh evidence checks. The handler sends a quote, separately reserves, and books after customer acceptance.
- **Case 5:** New collection evidence invalidates a C1 recommendation or unreserved quote. The handler may quote C2 and independently reserve only with current evidence, valid terms, real capacity and no applicable restriction.

Test state and customer-visible commitments, not exact generated wording. The observer must be able to identify the triggering event, the changed evidence, and the action. Future scripted events must remain hidden from the agent.

Component responsibilities, tools, shared-state routing, and reservation guards are specified in `freight-forwarder-component-plan.md`. These documents describe planned behavior, not implemented application behavior.
