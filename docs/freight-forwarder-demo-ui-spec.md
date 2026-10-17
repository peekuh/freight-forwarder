# Freight-forwarder demo: functional UI specification

## Purpose and scope

This is a standalone functional handoff for a design tool. Specify what the interface displays and does, not its visual design. Do not choose layout, colours, typography, component libraries, frameworks, or agent architecture.

One person operates the demo, impersonating several shippers and injecting outside-world events. The system under demonstration is a customer-facing freight forwarder that also consolidates shipments. It evaluates enquiries against capacity, competing opportunities, costs, collection feasibility, deadlines, and existing commitments.

Use three functional pages: **Chats**, **Dashboard**, and **Events**. Container capacity belongs on the Dashboard, not on a fourth page. Each page remains part of the same live demo run. Moving between pages must not stop processing or reset state.

The business contract is defined in `freight-forwarder-demo-world.md`. This UI spec adopts the latest intake decision: shippers paste details directly into chat; the system interprets those messages into internal enquiry data. No intake form, guided questionnaire, or separate submit/review workflow.

Small scope means a small entity/schema set, not a single lane. Show each departure's stored origin→destination pair. A greeting is normal chat; missing endpoints remain unknown until the shipper supplies them, and available departures must not be treated as default customer requirements. An unsupported pair receives an honest no-matching-service explanation; alternatives require explicit customer agreement.

All content and prices in the example below are synthetic. The design may show these as illustrative states; the implemented UI must show real state and actual agent messages rather than replaying prewritten answers.

## 1. Shared demo behavior

- One shared world and one shared simulation clock across all chats, pages, and browser views of the current run.
- Display the current simulation date/time and UTC label. All response deadlines, reservation expiries, event timestamps, and cutoffs refer to this clock.
- For the initial demo, simulation time advances only through the Events page. Processing and live updates still happen immediately; a stopped simulation clock does not pause the agent. Label this clearly as manual simulation time. Do not display a countdown that ticks using the computer's wall clock.
- The operator can switch pages without losing conversations, unsent chat drafts, selected conversation, or in-flight work. Reloading a page restores the current run's confirmed state rather than creating another demo run. Unsent-draft recovery after a full reload is not required.
- Empty/loading data is distinguishable from genuine zero capacity or zero enquiries.
- Where a live connection is lost, identify displayed state as potentially outdated. Restore current state on reconnection; do not silently show stale capacity as confirmed availability.
- No login, user management, or role-switching workflow. The pages are distinct perspectives for the same demo operator; customer-facing chats must still exclude internal or other-customer information.

## 2. Chats page

### 2.1 Creating and switching conversations

Required controls: **New chat**, selection of an existing chat, a multiline message composer, and **Send**.

- New chat creates an independent conversation with an automatically assigned shipper label, such as Shipper A, Shipper B, and Shipper C. Do not add an identity-creation form.
- One chat corresponds to one simulated shipper and one enquiry for this demo. A separate shipment enquiry uses another chat. Customer-account reuse across multiple enquiries is not needed.
- Creating an empty chat does not create an active business enquiry or reserve capacity. The first sent request starts the system's work.
- Switching conversations preserves each transcript and its unsent draft.
- The operator must be able to send A's request, switch immediately to B, and send B's request while A is still being processed. There must be no application-wide busy lock.
- A follow-up message can also be sent in A's chat while work on A is underway, for example a newly urgent response deadline. The composer does not stay disabled for the duration of an agent response.
- Replies and status changes continue arriving in inactive chats. A small new-message indication identifies a chat needing attention without forcing the operator to switch to it.
- Tab/list-based switching is sufficient. A split-screen workspace, movable windows, and separate pop-out controls are not required.
- Do not add rename, archive, or delete-conversation features. Resetting the demo is the way to start clean.

### 2.2 Sending shipment details

The operator pastes a normal message such as:

> Please arrange 4 m³ from Singapore to Rotterdam, pickup zone Z1. The cargo is ready on 12 October 2026 at 09:00 UTC. It must reach the destination warehouse by 20 October at 18:00 UTC.

- Preserve pasted multiline text. Sending this message is the submission; no additional form, extraction-review screen, or confirmation wizard follows.
- Show the submitted message and receipt/pending state. Do not label a message delivered until receipt is acknowledged.
- The system can acknowledge the relevant facts it understood in a normal reply, then start evaluating the request.
- If an essential fact is absent or ambiguous, the reply names that gap concisely. Do not invent values or launch a predefined intake interview. The operator can supply the answer in another message.
- No attachments, file uploads, voice input, templates menu, or automatic sample-message sending.
- Later messages can change a response deadline, correct a volume, join a waiting list, accept quoted terms or a named reservation, decline, or withdraw the enquiry. These use the same composer.

### 2.3 Customer-visible information

Each conversation shows its shipper label, enquiry identifier once available, transcript, and current customer-facing state. Relevant states are:

- **Working on your enquiry** — no capacity commitment.
- **Information needed** — a decisive fact is missing; identify it in the conversation.
- **Waiting / waitlisted** — no capacity reserved; distinguish a customer-approved waiting list from temporary evaluation delay in the explanatory message.
- **Quoted — no space held** — price and service proposal only, subject to availability.
- **Reserved until [time]** — a separate confirmed capacity hold against a quote, not yet a booking.
- **Acceptance pending** — acceptance has been sent but final outcome is not yet confirmed.
- **Booked** — confirmed booking ID and agreed terms.
- **Reservation expired / closed** — communicate what happened. An expired hold may leave the enquiry quoted or waitlisted; it does not automatically withdraw the quote or the enquiry.

These are UI descriptions, not a requirement to add new domain statuses for every processing step.

A quote message includes quote ID, price, scope, volume, proposed schedule and price validity. It explicitly says "Space is not reserved and remains subject to availability." Sending a quote has no capacity effect and never needs orchestration approval.

A successful reservation message includes its ID, linked quote, volume, and actual expiry. It states that space is held and that acceptance before expiry can book it. Natural acceptance clearly referring to the current terms is sufficient; copying an ID is not mandatory. Holds default to five minutes from creation, shortened if provider confirmation is due earlier. Accepting an unreserved quote is not a booking. Capacity must first be reserved, or the agent must explain why it cannot.

Proactive replies appear in the same conversation. Historical quoted terms remain unchanged; the status of a linked reservation or booking is shown separately. No checkout form or additional customer workflow is introduced.

The enquiry handler judges holds within actual customer consent. Shipment details alone produce a quote and a question about a five-simulated-minute hold, with no reservation. A clear yes or explicit request permits an optional actual hold without a redundant ask; hold consent does not book. No positive orchestrator permission or global review-pending blocker appears in the UI. Show actual applicable restrictions and real evidence/capacity limits through existing status and activity views. Clearing a restriction creates no reservation.

Fresh interest after expiry requires local revalidation and a new reservation ID, not orchestrator approval. Existing valid holds remain protected and confirmable when comparative information arrives later. The UI layout and ordinary operator messages stay unchanged; do not add an approval queue or timing controls.

Never show another shipper's identity, quoted price, private messages, or the forwarder's internal cost and profit calculations in a shipper conversation.

### 2.4 Pending or failed actions

- An acceptance message is not a booking confirmation. Show pending until the system confirms the outcome.
- If the apparent expiry passes while acceptance is in flight, the outcome is determined by authoritative receipt time, not the browser's countdown. Do not announce expiry and release locally while acceptance is unresolved.
- On a definitely failed send, preserve the text and show failure rather than a fabricated response. If receipt is uncertain, show that the outcome is unknown until synchronized; do not blindly resubmit a booking acceptance.
- A system error must remain visible as an error, not as a successful enquiry decision. No fake agent messages should hide it.

## 3. Events page

This is the operator's interface to the external mock service. It changes facts; it does not command which shipper the agent should choose.

Provide a small set of specific controls, not a generic event builder or raw JSON editor.

### 3.1 Confirm a booking cancellation

- Select an existing confirmed booking.
- Show its booking ID, owner, container, and volume so the operator can choose correctly.
- Apply **Confirm cancellation**. This represents an authoritative cancellation, not a customer merely asking about cancellation.
- Report the applied event and affected booking after confirmation from the mock service.
- Cancelling an already-cancelled booking must not release capacity again.
- Do not allow typing a replacement remaining-capacity number.

### 3.2 Update a collection / fulfilment estimate

- Select an enquiry and candidate container.
- Show the current estimate and its status.
- Allow the operator to update only the facts relevant to the demo: provider status (provisional, confirmed, or unavailable), estimated warehouse arrival, latest confirmation time, and incremental collection/handling/other-service costs.
- Existing values remain unchanged unless edited. Clearly distinguish missing evidence from a zero cost.
- Apply the update as new provider evidence. The agent then determines whether it changes its recommendation; the UI does not automatically choose a container or quote.

### 3.3 Update container timing

- Select a container departure.
- Show and allow updates to the warehouse cutoff, departure time, and estimated destination-warehouse arrival.
- Apply only the edited fields as a schedule update.
- This does not directly amend an existing customer promise or silently move a booking.

### 3.4 Advance simulation time

- Show the current simulation time.
- Enter a positive number of minutes and select **Advance time**.
- The shared clock moves forward and the system handles reservation expiries and deadlines without requiring another shipper message.
- All pages reflect the new time. Ordinary time controls cannot move it backward.
- No speed slider, auto-play scenario runner, or pause-agent switch.

### 3.5 Reset for another demonstration

This is the one necessary demo-lifecycle control.

- Choose from a small set of named, pre-seeded starting fixtures and select **Reset demo**.
- Confirm because this clears the current run's chats, generated offers/bookings, and activity history, restores seed records, and resets simulation time.
- Fixture selection chooses initial data only; it does not trigger future events or prescribe the agent's answers.
- Responses from the previous run must not appear after reset.
- Do not provide a fixture editor or general database editor.

### 3.6 Event application feedback

Show the latest submitted event's target, requested change, and whether it is applying, applied, or failed. The event's successful application is separate from the agent finishing its reaction.

While an event is applying, prevent accidental duplicate submission of that same action. Do not disable unrelated chats or the entire demo. Failed events leave world state unchanged and show a concise explanation.

Customer enquiries, quote/reservation acceptance, and customer deadline amendments must be sent through Chats, not duplicated as operator shortcuts here. Do not add “make B win,” “send A a quote,” or “force reevaluation result” controls.

## 4. Dashboard page

Read-only observer view. It explains what the system is working on and why its position changed. It is not a manual dispatch, pricing, or approval console.

### 4.1 Enquiry overview

Show one entry per submitted enquiry with:

- Enquiry ID and shipper label.
- Requested volume, or “not yet established” while the request is being interpreted.
- Business status and the agent's latest factual activity/waiting reason.
- Current relevant container, if one has been selected or offered.
- Quote ID, active reservation expiry, or confirmed booking ID, as applicable; never treat these as the same state.

Include current-run booked and closed enquiries so the outcome does not disappear from the demo. Empty chats are not listed. No search, filters, pagination, KPI tiles, or separate customer details pages are needed for this small dataset.

Selecting an enquiry exposes its progress history on this page and provides a way to return to the matching shipper chat.

### 4.2 Progress history

Each progress event shows its time, associated enquiry, concise factual description, and relevant evidence reference such as a booking, offer, container, or provider update.

Example descriptions, emitted only when true:

- “Request received; checking shipment requirements.”
- “C1 has insufficient space for this shipment.”
- “B is a potentially better opportunity; comparing both enquiries.”
- “Quote Q-B1 sent; no space held.”
- “Reservation R-B1 created against Q-B1; capacity held until 09:11.”
- “A is waiting while B's existing reservation remains active.”
- “Booking BK-02 cancelled; reconsidering A.”
- “Collection arrival is now after C1's cutoff; checking C2.”
- “B accepted R-B1; booking BK-B1 confirmed.”

For a revised decision, show the old conclusion, new evidence, revised conclusion, and actual action taken. A short, event-backed explanation is sufficient; no raw chain of thought or model/tool debug console.

Business waiting must not look like a hung request. Show the reason and the deadline/event being awaited. “Processing” is used only while work is actually active.

Do not fabricate progress percentages, confidence scores, checkmarks, predetermined processing stages, or event histories. Selecting another enquiry does not trigger more processing or duplicate actions.

## 5. Container capacity on the Dashboard

For each container in the selected fixture, show its identity/route, operating status, warehouse cutoff, departure, and an abstract pictorial representation of usable volume.

The representation must distinguish and numerically label:

- **Booked:** confirmed shipment volume.
- **Reserved:** volume held by active reservations, awaiting customer acceptance.
- **Available:** volume not booked or reserved.

The proportions must match the numeric totals. Identify the shipper, reservation, linked quote, and expiry for each hold so the operator can explain why A cannot reserve that space. No 3D loading, individual pallet geometry, packing animation, or drag-and-drop allocation.

Required behavior:

- New enquiry, draft, or sent quote: no capacity change.
- Successful reservation: available space becomes reserved.
- Timely acceptance of that hold: reserved becomes booked, with available volume unchanged.
- Reservation expiry or release: reserved becomes available.
- Confirmed booking cancellation: booked becomes available.
- Passing a converted reservation's former expiry: no capacity change.

Update from confirmed world state without a manual refresh. Never animate a guessed allocation before it has been confirmed. Enquiry state, chat commitments, and capacity must reflect the same underlying facts. Unknown or outdated capacity must not be presented as zero or as freshly confirmed availability.

The control is read-only. Every volume change must be attributable to a real reservation, acceptance, expiry, decline, or confirmed cancellation.

## 6. Representative case 4 content for the design tool

These are different states of the same interface, not requests for additional pages.

### Initial fixture

- Only C1 is initially open for the requested example lane. Other lanes remain visible as separate departure data, not silent substitutes for the request.
- C1 has 30 m³ usable volume; confirmed bookings occupy 25 m³ and 3 m³.
- Simulation time starts at 12 October 2026, 09:00 UTC.
- Warehouse cutoff: 12 October, 16:00 UTC.
- Departure: 13 October, 06:00 UTC.
- Estimated destination arrival: 18 October, 12:00 UTC.
- A requests 4 m³ and requires delivery by 20 October, 18:00 UTC.
- The fresh confirmed fulfilment estimate supports warehouse arrival at 14:00, acceptance by 11:30, and $350 incremental costs. A $500 offer meets the $100 minimum contribution policy.

### Historical customer conversation excerpts

**A:** “Please arrange 4 m³ from Singapore to Rotterdam, pickup zone Z1. The cargo is ready today at 09:00 UTC. It must reach the destination warehouse by 20 October at 18:00 UTC.”

**Forwarder:** “The 13 October departure currently has only 2 m³ available, so I cannot reserve your 4 m³ shipment. Would you like me to contact you if enough space becomes available before collection closes?”

**A:** “Yes, keep me on the waiting list.”

After a confirmed external cancellation and fresh feasibility checks:
This preserved example predates ask-first holds. Its waiting-list reply does not authorize a reservation. In the current details-only flow, the quote must ask whether A wants a five-simulated-minute hold and capacity stays unchanged until actual customer consent arrives. The reservation and booking excerpts below are conditional on that missing consent, not a current executed conversation.


**Forwarder:** “Quote Q-A1 is $500 for collection, consolidation, and transport of your 4 m³ shipment to the destination warehouse. Departure: 13 October at 06:00 UTC. Estimated arrival: 18 October at 12:00 UTC. Price quote only: space is not reserved and remains subject to availability. Customs, duties, insurance, and last-mile delivery are not included.”

After the separate reservation tool succeeds:

**Forwarder:** “Reservation R-A1 now holds 4 m³ against quote Q-A1 until 09:11 UTC today. Reply ‘Accept R-A1’ before then to book.”

**A:** “Accept R-A1.”

**Forwarder:** “Confirmed: booking BK-A1 for 4 m³ at $500. Your shipment is now booked.”

The 09:11 expiry assumes reservation creation at 09:06 with the five-minute default. Quote sending alone does not start this clock. Use actual simulation timestamps, not hard-coded example times.

### Capacity states

| Confirmed world state | Booked | Reserved | Available |
|---|---:|---:|---:|
| Initial / A waitlisted | 28 m³ | 0 m³ | 2 m³ |
| BK-02's 3 m³ cancellation applied | 25 m³ | 0 m³ | 5 m³ |
| Q-A1 sent, before reservation | 25 m³ | 0 m³ | 5 m³ |
| A's 4 m³ reservation created | 25 m³ | 4 m³ | 1 m³ |
| A accepts | 29 m³ | 0 m³ | 1 m³ |
| Former reservation expiry passes after conversion | 29 m³ | 0 m³ | 1 m³ |

Cancellation is triggered on Events and becomes visible on Dashboard. A may receive a proactive quote in its chat. A subsequent reservation requires an existing explicit hold request or a reply consenting to the hold question, not merely shipment facts or waiting-list consent. Quote sending and reservation are distinct transitions; the event history must show which actually consumed space, without artificial UI delays.

## 7. Design states and functional acceptance checks

The design handoff must cover these meaningful states without adding features:

1. Several independent chats exist, with A and B both undergoing work. The operator can switch, preserve drafts, and submit a deadline update while processing continues.
2. B has a live reservation while A is waiting for allocation. A may still receive a price-only quote; the Dashboard must not show B's held capacity as available.
3. B accepts its reservation before expiry. Exactly one booking appears in chat, enquiry state, and capacity totals.
4. B's hold expires when time advances. Capacity is released; A may obtain a separate reservation against its quote, but is not automatically booked.
5. A announces an earlier deadline while B's reservation remains active. Progress records show the updated constraint, but B's promised expiry is not silently shortened.
6. An external cancellation causes the case 4 progression shown above under A's prior explicit hold request. Without that request, expect a quote and hold question, not reservation.
7. A collection update invalidates an unsent C1 recommendation. Progress identifies the conflicting timing and C2 is offered only if current evidence supports it. A rejected or unavailable alternative is an acceptable truthful result.
8. A request is missing a decisive fact; an event fails; or live state is temporarily unavailable. The UI communicates the actual limitation rather than showing a success state.

Case timing constraint: cases 1-3 manually introduce ordinary B while genuinely reservable A processes. Complete supported enquiries have confirmed evidence regardless of identity or order. There is no execution pause, hidden delay, or provider gate. If A reserves before relevant B information arrives, preserve A's hold and report that outcome. Arrived notices enter the next actual model snapshot, and stale reserve intent requires fresh model assessment under the transactional guards. Never await a future alert or preselect B.

## 8. Explicit exclusions

No guided intake, customer forms, file upload, voice, payments, maps, 3D containers, analytics, revenue charts, user administration, approval workflows, manual price overrides, editable capacity, database editors, chat export, auto-play scenario buttons, scripted agent replies, or production integration settings.

No exact visual arrangement, colour system, typography, animations, or implementation technology is prescribed. Keep only the interactions needed to operate and observe the five scenarios.

## Decisions resolved for this handoff

- Multiple chat windows means independent concurrent conversations; switching between them is enough. Split-screen is not required.
- One chat is one shipper/enquiry. Automatically label it; no account setup.
- Requests are pasted text, interpreted by the system. The earlier structured intake UI is superseded.
- Manual simulation time makes timed cases reproducible without waiting in real time. World and agent updates are still live.
- Named seed selection plus Reset demo supports repeating the scenarios without a data-editing product.
- Events changes evidence; the Dashboard observes; Chats is where customer decisions are expressed.

No blocking question remains for functional UI design. These are proposed behavior requirements, not implemented or tested UI behavior.
