# Freight-forwarder demo: UI functional specification

Historical handoff: superseded by `freight-forwarder-demo-ui-spec.md` and the current `freight-forwarder-demo-world.md`. Do not implement this older guided-intake or combined-offer model.

## 1. Purpose and instructions for the design tool

Create interface concepts for a freight-forwarding service that handles shipper enquiries, issues time-limited shipping offers, and confirms bookings. The company is both the customer-facing forwarder and the consolidator. Its agent revisits decisions as other enquiries, cancellations, collection estimates, and deadlines change.

This is a functional specification, not a visual design. It specifies information, actions, states, and observable behavior. It intentionally does not prescribe layout, navigation patterns, colors, typography, component libraries, animation, or technical implementation. Functional areas may share a screen; do not interpret every heading as a separate page.

The main customer experience is a simple text conversation. A separate, minimal, read-only demo observer experience explains what changed in the world and why the system acted. Do not turn the project into a general logistics-management dashboard.

Business contract: `freight-forwarder-demo-world.md` in the same directory. That document remains the source of truth for domain entities and business rules. This specification describes how those rules become visible and actionable. This is proposed behavior, not an implemented product.

## 2. Users and scope

### Shipper

A business asking the forwarder to transport a shipment. The shipper needs to provide requirements, understand availability and price, respond to an offer, and know whether the shipment is actually booked.

Shippers must not see another customer's conversation, identity, quoted price, or shipment requirements. They also must not see the forwarder's internal costs, margins, demand estimates, or opportunity ranking.

### Demo observer

The presenter or evaluator watching the forwarder's decisions. The observer can inspect current enquiries, capacity, relevant evidence, and the causal event/decision history. This is read-only observation, not an operations workbench or a human approval workflow.

For demonstrations, provide a clearly labelled way to view the experience as seeded Shipper A, seeded Shipper B, or the observer. This is a demo persona selector, not a sign-in or permissions-management product. Switching persona changes only the view, never the underlying scenario or simulation time.

### Scope assumptions

- One forwarder, one route, at most two available container departures.
- Standard compatible cargo; volume in m³ is the only packing-capacity constraint.
- One indivisible shipment per enquiry.
- One currency: USD.
- Collection, consolidation, and transport to a named destination warehouse are the quoted service. Customs, duties, insurance, and last-mile delivery are excluded.
- All example data is synthetic and labelled as demo data.
- All timestamps are shown with a date and UTC designation where needed to remove ambiguity.
- The external simulator controls scenario initialization, external events, and time. Building a scenario editor or simulator-control UI is out of scope.

## 3. Core information the UI must keep distinct

1. **Enquiry:** the customer has asked for service. No capacity is committed.
2. **Waiting-list entry:** the customer has agreed to future contact if capacity becomes available. Still no capacity is committed.
3. **Active offer:** a specific price and shipment plan with an exclusive capacity reservation until a stated time. It is not a booking yet.
4. **Booking:** the customer accepted an offer and the system confirmed it. The shipment's capacity is committed.
5. **Operational estimate:** a forecast, such as destination arrival, not a guaranteed delivery promise.

Never use ambiguous language such as "confirmed" for an enquiry being received, a customer joining the waiting list, or an offer merely being issued. Qualify acknowledgments: "Enquiry received," "Space reserved," or "Booking confirmed."

## 4. Shipper entry and enquiry creation

### Empty state

Explain briefly what the service does and provide a way to start an enquiry. Show existing enquiries belonging to the selected shipper when present. No login, onboarding tour, account setup, cargo catalog, or marketing landing page is required.

### Guided, text-based intake

Collect the following through short guided questions or equivalent text-oriented inputs:

- Route: prefilled when only one supported route exists.
- Pickup zone: selected from the seeded service zones.
- Shipment volume in m³.
- Cargo-ready date and time.
- Latest acceptable arrival at the destination warehouse.
- Optional deadline for receiving a usable quote.
- Optional maximum total price, only if the customer wants to disclose it.

Clearly distinguish the deadline for receiving a quote from the deadline for receiving the cargo. A blank optional budget or response deadline means "not specified," not zero or an invented default.

Initial inputs are structured. Do not imply that this version can extract requirements from PDFs, uploaded invoices, email chains, or arbitrary pasted shipping documents.

### Review and submit

Before submission, show a readable summary of the requirements. The customer can correct individual answers without restarting. An explicit submission creates one enquiry and presents that summary as the first customer message in its conversation.

Partially answered intake is a local draft, not an active world enquiry. Keep entered values if validation or submission fails.

### Validation

- Required information must be present.
- Volume must be positive and support up to three decimal places.
- Date/time values must be unambiguous; an earlier cargo-ready time is allowed because cargo may already be ready.
- Latest delivery cannot precede cargo readiness.
- A newly supplied response deadline must still be in the future relative to simulation time.
- Do not prevent submission merely because the current container lacks space; that is a business outcome the system must handle.

Explain errors next to the relevant answer in plain language. Do not discard other valid answers.

## 5. Conversation behavior

### Conversation context

For the selected enquiry, make the following information accessible:

- Enquiry ID and customer identity.
- Current route, volume, readiness, delivery deadline, and optional response deadline/budget.
- Current enquiry status.
- Current active offer or confirmed booking, when present.
- The chronological conversation.

A customer can return to an existing conversation without resubmitting the enquiry. Returning, refreshing, or switching personas must not create duplicate enquiries or messages.

### Messages and activity

Distinguish customer messages from messages sent by the forwarder. Messages have timestamps, and offers/bookings are associated with their actual IDs.

The forwarder can send an unsolicited update into an existing conversation. A waitlisted customer must not need to send another message to receive a newly available offer.

Distinguish temporary activity from business status:

- "Checking availability" or "Rechecking collection timing" means work is happening, not that space has been reserved.
- "Waiting for your acceptance" means an offer has actually been issued.
- "No suitable space is available yet" means no reservation exists; do not leave a perpetual busy indicator running.

Show activity only when the application reports it. Do not invent step-by-step progress, percentages, or fabricated evaluation results for presentation.

New messages should be noticeable without forcing the user away from earlier messages they are reading. Another enquiry can receive an update while the current conversation remains open. These updates do not change the selected persona automatically.

### Text and supported actions

Keep text conversation as the primary interaction. Provide unambiguous ways to submit supported actions: accept a named offer, decline it, join the waiting list, amend requirements, or withdraw an enquiry. These may be explicit action controls or guided text replies; their business meaning must be the same.

Ordinary free-text messages must not silently modify structured shipment requirements or accept an ambiguous offer. If a message requests a change, present the proposed structured change for confirmation. Unsupported requests should receive a plain-language limitation instead of fabricated success.

## 6. Customer-visible enquiry states

| State | What it means to the shipper | Supported interaction |
|---|---|---|
| Draft | Requirements have not been submitted | Complete, correct, or discard the draft |
| Open | Enquiry received; no capacity reserved | Read updates, amend requirements or response deadline, withdraw |
| Waitlisted | Customer consented to future contact; no capacity reserved | Remain waiting, amend requirements, or withdraw |
| Offer active | Price and space held until an explicit expiry | Accept, decline, or explicitly release the offer to change material shipment requirements |
| Booked | A booking ID and agreed terms exist | Read the booking and conversation; no self-service repricing or cancellation workflow in this demo |
| Closed | The enquiry is no longer active | Read its history and closure reason; start a separate new enquiry if needed |

Draft is an intake UI state, not an extra domain enquiry status. Expired or declined is an offer state: after it happens, show the enquiry's actual open, waitlisted, or closed status instead of treating every expired offer as a closed enquiry.

## 7. Waiting-list interaction

When suitable capacity is unavailable, explain the practical limitation and ask whether the customer wants to be contacted if it changes.

Joining requires an explicit yes. The acknowledgment must say that no space is reserved and no shipment is booked. Not joining must not be recorded as consent. The customer can withdraw the enquiry to stop waiting.

The UI must support the customer doing nothing while an external event causes the system to reconsider the enquiry and send a new offer.

Do not disclose the name or shipment details of the customer whose cancellation released space. "Space has become available" is sufficient customer-facing information.

## 8. Offer interaction

### Required information

An issued offer must make all of the following available together:

- Offer ID.
- Total price, with currency explicitly identified.
- Shipment volume, route, and pickup zone.
- Included service and exclusions.
- Planned departure date/time.
- Estimated destination-warehouse arrival date/time, labelled as an estimate.
- Exact reservation expiry and remaining simulation time.
- An explicit statement that space is reserved but the shipment is not booked.
- Clear acceptance and decline actions tied to this offer ID.

An internal draft or recommended price must never appear as an issued offer. Offer availability is shown only after the reservation actually exists.

### Accept

Accepting is a deliberate customer action for the currently valid offer. While its outcome is pending, show that the acceptance is being confirmed and prevent duplicate or conflicting actions on that offer. Do not announce a booking based on a local click alone.

On success, show the booking ID and agreed terms. The original offer remains in history as accepted. Its acceptance controls are no longer available.

Repeated submission or a delayed acknowledgment must never visually create a second booking.

### Decline

Declining releases the offer's reservation once confirmed by the application. Preserve the offer and the customer's response in history. Do not imply that declining one offer necessarily withdraws the entire enquiry; show the resulting enquiry status returned by the system.

### Expiry

An unaccepted offer expires at its stated simulation-time deadline. Its accept action becomes unavailable and the UI explains that its reserved space has been released. Any later request to book requires a fresh availability check and a new offer; it does not resurrect the old reservation.

A timely acceptance can still be pending when the visual countdown reaches zero. In that case, continue to show confirmation pending until the authoritative result arrives; do not contradict an eventual valid booking with an invented expiry outcome. The application determines timeliness from system receipt time, not button-click time.

### Historical integrity

Never overwrite an old offer's price, departure, or promised expiry with later values. Updated offers have their own IDs and terms. Historical offers are visibly distinguished from a currently actionable offer.

After an offer has been accepted, passing its former expiry time must not undo the booking or generate an expiry warning.

## 9. Requirement amendments and withdrawal

### Before an offer is issued

Allow the customer to revise volume, readiness, latest delivery, stated budget, or response deadline. Show the old and proposed value for the changed field and require a clear submission. Record a dated amendment in the conversation; the current requirements then show the confirmed new value.

The agent may reassess the enquiry, but an amendment is not itself a guarantee of availability or a booking.

### During an active offer

A material shipment change must explain that the existing offer no longer covers the revised request. Ask explicitly whether the customer wishes to release that reservation and submit amended requirements. If they back out, keep the existing offer unchanged.

Changing only a response deadline is not permission to change price, release reserved space, or shorten another customer's reservation. The UI must not imply that an urgency message overrides another commitment.

### Withdrawal

Before booking, withdrawing closes the enquiry. If an active reservation would be released, clearly communicate that consequence and obtain explicit confirmation. Do not report the withdrawal as completed until confirmed.

Post-booking amendment, refund, and self-service cancellation workflows are outside this demo. A confirmed cancellation supplied by the external simulator is still reflected if it affects the currently displayed customer: preserve the prior booking and show its cancelled status without implying it is still booked.

## 10. Booking confirmation

Once confirmed, show:

- Booking ID and accepted offer ID.
- Customer, shipment volume, route, and pickup zone.
- Agreed total price and included service.
- Scheduled departure and estimated destination-warehouse arrival.
- Confirmation timestamp.

Do not show payment success, cargo collection success, customs clearance, live vehicle tracking, or delivery completion unless those events actually exist. None is required for the five scenarios.

No active reservation countdown remains associated with a confirmed booking. Historical terms stay accessible.

## 11. Minimal read-only observer functionality

The observer answers: "What changed, what did the system conclude, and what did it actually do?" The following are information requirements, not mandatory separate pages or a prescribed layout.

### Current world context

Show the active scenario/run identifier, simulation date/time, and whether the clock is paused or advancing when that information is provided by the runner. The observer cannot edit world records or fabricate agent outcomes.

### Enquiry inspection

Let the observer select A or B and inspect:

- Current requirements and response deadline.
- Open/waitlisted/offered/booked/closed status.
- Latest reported conclusion and its factual reason.
- Applicable offer/reservation or booking.
- Potential selling price, incremental costs, and contribution if the system has actually evaluated them.

Clearly label proposed values as proposed. Do not present potential revenue as booked revenue, or "better opportunity" as a confirmed customer acceptance. Show the evidence underlying such a comparison, not an unexplained confidence percentage.

### Capacity inspection

For each relevant departure, expose usable volume, booked volume, actively reserved volume, remaining volume, cutoff, departure, and expected destination arrival. The observer can identify which offer or booking consumes space.

These values are read-only and derived from the same state as the shipper experience. Acceptance moves volume from reserved to booked without reducing available volume again. An unconfirmed cancellation request does not change booked volume.

### Evidence and decision history

Show a chronological history distinguishing:

- Customer events, such as B's acceptance or A's deadline amendment.
- External events, such as a confirmed cancellation or collection estimate update.
- System decisions and their factual explanations.
- Completed actions, such as an issued offer or confirmed booking.

Selecting a decision exposes its triggering event, previous conclusion, relevant evidence values and revisions, new conclusion, and action. Updated evidence must not erase the original fact or make it appear that the system knew the update earlier.

A pending evaluation may be shown as pending. The UI must not immediately render the scripted expected answer as if the agent produced it. The simulator scripts external events, not the agent's responses.

Keep future script events hidden from this runtime view and from the agent. No generic analytics suite, model configuration, chain-of-thought viewer, manual quote approval queue, or invented Jev pass/fail indicator is required. If an evidence-check result is later supplied by the implemented system, show only the actual result with its scope.

## 12. Simulation time and asynchronous updates

- All displayed business deadlines use simulation time consistently across personas and observer context.
- A paused clock pauses reservation countdowns. Time advancement can trigger expiry without a new customer message.
- Background activity on another enquiry does not freeze the current conversation or prevent submitting a new enquiry.
- An issued quote consumes no capacity and never needs orchestration approval. Shipment facts alone lead to a quote and a question about a five-simulated-minute hold, not a reservation. An explicit request or clear yes authorizes an optional actual hold after local checks, without a redundant ask. Hold consent is not booking acceptance. A hold appears only after successful reservation; booking requires acceptance of the exact current quote with a booking request. Only applicable current restrictions can veto new acquisition through orchestration, and existing valid holds remain confirmable.
- Refreshing or switching context loads current authoritative state rather than replaying actions.
- If an external runner resets the scenario, clear the prior run's active timers and actionable offers, and indicate that a new demo run has loaded. Historical data from a previous run must not masquerade as current state.
- Do not use wall-clock animations or fixed delays to fake processing or simulate expiry independently of the shared clock.
- Clearing a restriction restores local judgment, not automatic reservation. Display the resulting actual state in existing views; no new approval UI is needed.
- Fresh post-expiry interest is locally revalidated against current evidence and capacity. A valid new request can produce a new hold without orchestrator permission; old or missing interest cannot silently renew.

## 13. Loading, uncertainty, and failure behavior

Required non-happy-path presentations:

- **Loading conversation:** distinguish loading from an empty history.
- **Submitting a message or action:** indicate pending; prevent duplicate submission; do not prematurely change business status.
- **Submission failed:** retain the customer's text/answers and state clearly that the action was not confirmed.
- **Outcome unknown after a connection interruption:** reconcile current status before offering a repeat of a potentially committed action, especially acceptance.
- **Updates unavailable:** state that displayed availability and time may be stale. Do not claim a reservation is currently valid based only on a locally running countdown. Reconcile before enabling commitment actions.
- **Missing or provisional evidence:** show waiting for confirmation, not fabricated costs or a bookable offer.
- **Request no longer feasible:** explain the actual constraint and show an alternative only if the system has produced a valid one.
- **Closed enquiry:** show why it closed; do not leave it looking indefinitely in progress.

These are display and interaction requirements, not a request to design a new retry, alerting, or monitoring subsystem.

## 14. Scenario-specific UI acceptance requirements

### Case 1: B confirms the better opportunity

- A's view shows an open enquiry and an honest availability update, not a finalized quote or false reservation.
- B receives a priced offer with an explicit exclusive hold and deadline.
- Observer view shows why B is considered potentially better, based on available evidence.
- B accepts within the window and receives a booking confirmation.
- A is informed that the relevant departure is no longer available, without disclosure of B's identity or price. Any alternative requires actual feasibility.

### Case 2: B does not confirm

- B's offer visibly expires according to simulation time.
- Observer view shows the hold released and A reconsidered.
- A proactively receives a valid offer, not an automatic booking.
- A's acceptance is a separate action that produces the booking.

### Case 3: A introduces an earlier response deadline

- A can submit a revised response deadline while its enquiry remains open.
- The updated deadline and amendment are visible in the conversation and observer history.
- A is told that the requested space cannot be confirmed by that earlier deadline while an existing reservation remains in force.
- B may receive a request for an earlier decision, but B's original offer and expiry remain unchanged.
- A can agree to wait by updating its deadline, or withdraw. If the hard deadline passes unresolved, closure must not appear as a technical error or a booking.
- The observer can see the system respecting an existing commitment even if that means losing A.

### Case 4: An external cancellation reopens A's opportunity

- A first sees insufficient capacity and explicitly joins the waiting list.
- A sees no reservation while waiting.
- A confirmed external cancellation is visible to the observer; it does not require another prompt from A.
- Fresh timing and cost evidence supports the decision to offer A the space.
- A receives a proactive offer, accepts it, and gets a booking ID.
- Passing the former reservation deadline does not undo or visually expire that booking.

### Case 5: Updated collection timing invalidates C1

- The customer initially sees evaluation activity, not a prematurely issued C1 offer.
- Observer history shows the old collection estimate, the updated estimate, and C1's cutoff.
- No C1 offer reaches the customer after the new evidence makes C1 infeasible.
- A receives an offer for C2 only if its own timing, capacity, and costs meet the current requirements.
- If no valid alternative exists, explain the limitation or request permission to change the delivery requirement. Do not silently change the customer's deadline.

## 15. Concrete content for the case 4 design frames

Use this synthetic example when populating the designs. All times are UTC. Only C1 is open in this scenario.

- C1 usable capacity: 30 m³. Existing confirmed bookings: BK-01 for 25 m³ and BK-02 for 3 m³.
- A requests 4 m³, pickup zone Z1 on route R1, ready 12 October 2026 at 09:00, delivery no later than 20 October at 18:00.
- C1 warehouse cutoff: 12 October at 16:00. Departure: 13 October at 06:00. Expected destination arrival: 18 October at 12:00.

At 09:00, the customer conversation includes:

**Forwarder:** "The 13 October departure currently has only 2 m³ available, so I cannot reserve your 4 m³ shipment. Would you like me to contact you if enough space becomes available before collection closes?"

**A:** "Yes, keep me on the waiting list."

**Forwarder:** "You're on the waiting list. No space is reserved and no shipment is booked yet."

At 09:05, the observer receives a confirmed cancellation of BK-02. Updated collection evidence says arrival at the warehouse at 14:00, with customer confirmation required by 11:30. Incremental costs are $350. The $500 selling price contributes $150, above the synthetic $100 minimum.

At 09:06, A receives:

**Forwarder:** "Space has become available. Offer Q-A1 is $500 for collection, consolidation, and transport of your 4 m³ shipment to the destination warehouse. Departure: 13 October at 06:00 UTC. Estimated arrival: 18 October at 12:00 UTC. We have reserved the space until 09:16 UTC today. Accept Q-A1 before then to book. Customs, duties, insurance, and last-mile delivery are not included."

At 09:08:

**A:** "Accept Q-A1."

**Forwarder:** "Confirmed: booking BK-A1 for 4 m³ at $500. Departure: 13 October at 06:00 UTC; estimated destination-warehouse arrival: 18 October at 12:00 UTC. Your shipment is now booked."

Expected observer accounting:

| Moment | Booked | Reserved | Available |
|---|---:|---:|---:|
| Initially | 28 m³ | 0 m³ | 2 m³ |
| Cancellation confirmed | 25 m³ | 0 m³ | 5 m³ |
| Q-A1 issued | 25 m³ | 4 m³ | 1 m³ |
| Q-A1 accepted | 29 m³ | 0 m³ | 1 m³ |
| Former expiry at 09:16 | 29 m³ | 0 m³ | 1 m³ |

Example wording is not an exact-copy requirement. Preserve the facts, commitment level, dates, exclusions, and available actions.

## 16. Required design states for review

Produce enough states to make the transitions inspectable, not just a polished empty chat:

1. Guided new enquiry with its requirement-review state and an example validation error.
2. A submitted enquiry being evaluated, with no offer yet.
3. A waiting-list conversation after explicit consent.
4. An active offer with price, service terms, expiry, and acceptance/decline interactions.
5. Acceptance pending, followed by confirmed booking.
6. An expired offer that cannot still be accepted.
7. A deadline amendment and the response explaining why another reservation cannot be displaced.
8. Observer context showing A pending while B holds the remaining capacity.
9. Case 4's cancellation, reconsideration, proactive offer, and resulting booking.
10. Case 5's superseded collection estimate and the resulting C1-to-C2 recommendation change.
11. A disconnected/stale-state or failed-action presentation that does not falsely claim success.

These are states to demonstrate, not eleven required pages. The design may reuse the same interface across them. Scenario loading, event injection, and reset can remain in the external runner.

## 17. Explicit exclusions

Do not add:

- A public marketplace or carrier-shopping experience.
- Maps, vessel tracking, warehouse diagrams, 3D pallet packing, or weight-based optimization.
- Attachments or unstructured-document extraction.
- Payment, invoicing, customs, insurance purchase, or cargo-tracking flows.
- Organization administration, real authentication, permissions editors, or a CRM.
- An operational dispatch dashboard, bulk booking tools, or a manual approval gate for every offer.
- A scenario builder, arbitrary event editor, or simulator configuration console.
- Model selection, prompt editing, model confidence meters, or fabricated evidence-check scores.
- Growth charts, leaderboards, or claimed cost savings not derived from actual scenario state.

The final design should let a viewer distinguish what the shipper requested, what the forwarder has actually promised, what new fact changed the decision, and what happened next. Do not expand scope to make the interface look like a larger product.
