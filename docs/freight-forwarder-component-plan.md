# Freight-forwarder demo: component and interaction plan

Proposed architecture, not implemented code. This follows the latest decisions: one persistent tool-using enquiry agent per chat; one intelligent orchestrator/allocator; deterministic event delivery; separate quotes and reservations; the shared allocation guard applies to new reservations, not quote sending or honouring an existing hold.

## 1. Shape of the system

One application backend and one SQLite database are enough for this demo. Background agent runs, event delivery, and simulation-clock actions are responsibilities within that application, not a collection of separately deployed services. The frontend uses ordinary requests for actions and a live event stream for updates.

There are two kinds of agent session:

- **Enquiry handler:** owns one customer conversation and investigation.
- **Orchestrator/allocator:** understands the current enquiries, decides which handlers need new information, and sets shared allocation policy.

There is no additional intelligent event-monitoring agent and no per-enquiry approval handshake. The dispatcher delivers facts; the orchestrator decides their business relevance. Enquiry agents use the reservation tool, which enforces the latest shared policy atomically.

## 2. Components and responsibilities

### A. Chat and operator inputs — deterministic application code

Receives customer messages, mock-provider updates, cancellations, clock advances, and reset commands.

**Customer messages:** record the original text, customer, enquiry, and authoritative receipt time. Put work into that enquiry's session inbox. Also record a world event for the orchestrator. New or changed customer input conservatively marks allocation as needing review immediately, before an LLM has finished interpreting it. In our one-route world this may briefly pause new reservations across the route. It does not stop chat, investigation, quoting, or acceptance of an existing reservation.

**External updates:** apply the selected business change through the appropriate handler. A booking cancellation, for example, changes a booking record; it does not directly overwrite a capacity total.

Record the mutation, required review guard, and event in one transaction. If the change fails, there is no successful event. Reset uses a new run identity so old queued work or late model responses cannot affect the restored world.

### B. Enquiry agents A, B, and so on — persistent tool-using sessions

Each session retains its transcript, a short investigation summary, latest proposal references, and what it is waiting for. This is persistent task context, not a continuously running model or an authoritative copy of capacity.

**Reads:** its customer's request, candidate departures, public capacity summaries, provider estimates, quote/reservation state, and the allocation decisions relevant to itself. It does not need other customers' private transcripts or prices; the orchestrator can see cross-enquiry proposals.

**Tools:**

| Tool capability | Purpose and boundary |
|---|---|
| Read enquiry context | Read latest requirements, messages, own quotes/holds/bookings, and addressed notices |
| Update requirements | Record interpreted changes with source-message references; backend validates field types, revisions, and scope, but does not pretend to prove language interpretation |
| Find departures / read capacity | Read schedules and derived available volume, without reserving it |
| Fetch fulfilment estimate | Query the mock provider for collection feasibility, confirmation deadline, and costs for this enquiry/container |
| Calculate price / contribution | Apply arithmetic and business limits in code, not model mental arithmetic |
| Record proposal | Save candidate departure, proposed price, contribution, evidence versions, and unresolved facts so the orchestrator can compare it |
| Check evidence with Jev | Assess a specific interpretation or proposal against cited evidence; details in section 6 |
| Send quote | Publish a price/service quote with explicit no-space-held wording; does not acquire the allocation guard or change capacity |
| Reserve space | The only operation acquiring new capacity; checks shared policy and current business facts atomically |
| Confirm booking / release hold | Honour explicit acceptance of an existing hold, or release it for an authorized customer decline/withdrawal; do not displace it for a better customer |
| Reply / record waiting condition | Communicate facts, ask a necessary question, or record an event/time to wait for without polling the model |

These are capabilities, not a requirement for a separate endpoint for every row. Only the relevant backend tools are exposed to each agent.

**Outputs:** messages to its own customer, updated requirements/evidence/proposals, and reservation or booking attempts. It cannot edit another enquiry, set capacity directly, clear its own allocation block, or fabricate provider facts.

### C. Orchestrator / allocator — one persistent tool-using session

Combines intelligent relevance routing and commercial allocation. Do not create a second LLM that merely forwards the same events to it.

**Receives:** committed business events and handler proposal updates. Events explain what changed; database reads establish what is currently true.

**Reads:** current enquiry summaries, each handler's working/waiting status, proposals and evidence gaps, candidate containers, existing commitments, cost/contribution comparisons, the demand profile, and time remaining.

**Tools:**

- Read a current world snapshot, including allocation revision and outstanding unprocessed customer inputs.
- Read an enquiry's proposal and source evidence when its summary is insufficient.
- Request targeted investigation from a named enquiry handler, such as rechecking collection on C1.
- Publish an allocation decision and addressed notifications into shared state in one operation, conditional on the allocation revision still being current.
- Record a scheduled reconsideration or business waiting condition.
- Optionally request a narrow Jev evidence assessment when support for an interpretation is uncertain.

**Outputs:** shared policy such as “A may quote but must wait to reserve C1; B may attempt reservation,” the evidence/reason for it, its validity conditions, and addressed work items for affected handlers.

A notification is a wake-up signal, not the decision's sole copy. A handler reads the stored decision. The policy itself does not consume volume: B must still call Reserve space successfully. If B never does, the orchestrator must not claim that B has a five-minute hold.

When information is incomplete, the orchestrator can request evidence and record a bounded wait. It must not label B more profitable merely because its selling price is larger or costs are unknown. Completing a review with “waiting for B's estimate until a stated deadline” is different from leaving the system forever in a technical “review in progress” state.

### D. Shared state — authoritative database, accessed through tools

Contains:

- Domain facts: enquiries, container departures, provider estimates, pricing policy, seeded demand profile.
- Commercial records: separate quotes, reservations, and bookings.
- Working proposals: candidate options, calculated contribution, evidence references, and unresolved facts.
- Allocation state: whether review is required, current allocation revision, and applicable per-enquiry/container restrictions.
- Coordination state: agent session summaries, addressed inbox items, waiting conditions, and pending customer messages.
- History: customer messages, short decision explanations, and committed events awaiting delivery.

A model's conversation memory is never the authority for remaining capacity. Figures are derived from confirmed bookings and live reservations.

No agent receives raw SQL or arbitrary-write access. The tool boundary determines which records an agent may read and what validated transitions it can request.

### E. Domain tools and business handlers — deterministic enforcement

These implement quote publication, reservation, booking, release, requirement updates, provider updates, and cancellation. Both agent tools and operator controls call these handlers rather than maintaining separate mutation logic.

**Send quote:** validates the quote's own requirements, costs, terms, and price validity. Records a price-only quote and customer message. It is allowed while allocation is under review; it does not promise space. Material commercial changes are made visible to the orchestrator through a proposal/event, but quote publication is not conditional on the orchestrator clearing an allocation guard.

**Reserve space:** within one transaction, checks that allocation review is resolved for the current revision, the enquiry/container is not blocked, the quoted terms and supporting facts are current, the shipment fits and meets timing/margin policy, and no duplicate hold exists. It then creates the reservation and records its confirmation event/message. There is no check-then-later-write race. A blocked call returns a reason and next condition, not a fake reservation.

**Confirm booking:** checks the customer's acceptance, reservation identity, agreed quote, expiry, and duplicate processing. Converts held volume into booked volume. New competition or a global review flag cannot veto an existing commitment.

**Customer-message boundary:** price quotes and capacity/booking confirmations refer to actual records produced by these tools. General explanatory replies cannot themselves change capacity or constitute a recorded reservation. The system must not treat an LLM's claim that it reserved space as a successful tool result.

### F. Event outbox, dispatcher, and session runtime — deterministic plumbing

The outbox stores events in the same transaction as fact changes. The dispatcher delivers committed events and remembers delivery progress; duplicate deliveries are tolerated using event IDs.

Routing is explicit:

- A customer message is delivered to its own handler using the chat/enquiry identity, without asking an LLM which chat owns it.
- Business-world events go to the orchestrator. The dispatcher does not decide which other enquiry handlers care.
- The orchestrator chooses recipients and writes addressed tasks/notices. The runtime delivers those exact tasks to the named handler sessions.

The runtime keeps at most one active turn per enquiry session and one orchestrator turn, while allowing A and B's sessions to run concurrently. Incoming work is durable and can be combined into one subsequent turn. An inactive session consumes no model calls.

The dispatcher may scan for undelivered outbox entries; it does not inspect every business table to infer what changed. This is background code, not an autonomous reasoning agent.

### G. Mock provider and simulation clock — controlled external world

The provider supplies seeded collection estimates, costs, confirmation deadlines, and uncertainty. Agents fetch these through tools. An operator change creates a new evidence revision/event. Reading unchanged provider data does not create another business update or trigger an event loop.

The manual simulation clock controls deadlines and reservation expiry. Default hold duration is five minutes from reservation creation, shortened by a provider deadline where necessary. Quotes have separate price validity.

At expiry the code releases an unaccepted hold and records the change. If a customer reply was received before expiry but its acceptance meaning is still being resolved, resolve that earlier input before reallocating the affected capacity. Show acceptance pending rather than falsely confirming or expiring it. Explicit replies naming the reservation make the common path unambiguous. An exactly-at-expiry or later acceptance cannot revive a hold.

The agent never sees future scripted events. Reset restores selected starting data and invalidates the previous run's work; it does not replay customer messages or choose winners.

### H. UI projection — confirmed records and factual progress

A live stream updates the Chats, Events, and Dashboard pages. The views read the same records; they do not independently calculate a different version of the world or optimistically claim capacity has been allocated.

The Dashboard distinguishes working, waiting for a customer, waiting for provider evidence, and allocation review. Progress is an observed event or a short evidence-backed agent explanation, not a fabricated percentage or hidden chain of thought.

## 3. How the shared guard works without per-quote approval

There are two questions, deliberately separate:

1. **Is allocation currently being reconsidered?** Code raises the review guard synchronously when relevant input changes, so protection does not depend on orchestrator response speed.
2. **After review, who should wait and who may try reserving?** The orchestrator records that judgment in shared policy.

For the single-route demo, use a conservative route-wide review guard. Unrelated enquiries may briefly wait to reserve; they can still investigate, talk, and quote. More selective guards are not needed yet.

The orchestrator can only publish its decision against the allocation revision it actually reviewed. If another event arrived, the old decision cannot clear the newer guard. It must read the latest facts and reconsider.

A raw customer input cannot be silently skipped when clearing review: its handler must record that it has been interpreted, needs clarification, or changes nothing. This is not a requirement to wait for every missing provider estimate; the orchestrator can explicitly decide how to treat known uncertainty. A reservation for A additionally requires that A has no earlier unprocessed requirement-changing input. This prevents reserving A's old volume while a correction is still being interpreted.

After selecting B, publishing a global “clear” flag alone is insufficient: A could race B to reserve. The decision must retain an explicit restriction on A for C1 while allowing B to try. That restriction needs a reason and a reconsideration condition, not an indefinite silent block. A successful B reservation is independently recorded and cannot later be preempted.

This removes an explicit request/approval handshake. It does not remove central allocation policy from the reservation decision.

## 4. What happens during an in-flight agent call

A model cannot absorb a new prompt halfway through generating. New work goes into its durable inbox. At the next tool boundary or turn, the handler reads the latest notice and state; cancellation of an obsolete call is optional, not the safety mechanism.

- A new B enquiry can make allocation stale without invalidating A's still-correct price quote. Do not discard all A's customer communication merely because B appeared.
- A change to A's own volume or costs invalidates actions based on A's old requirement/evidence revision.
- The reservation tool always checks current shared policy, even when the handler has not yet read the orchestrator's notice.
- The orchestrator cannot publish a decision from an obsolete snapshot.
- Already successful reservations and bookings remain commitments. New evidence may require a surfaced operational exception, not silent rewriting.

No model call runs inside a database transaction. Transactions protect short factual changes; LLM investigation happens outside them.

## 5. Case 1, using these components

1. A sends a request. Ingress persists it, marks allocation for review, and wakes A's handler. A investigates with tools and records its proposal. A may send a price-only quote but has not reserved anything.
2. B sends a request before A has a reservation. Ingress immediately raises the review guard again; B's handler investigates. The dispatcher notifies the orchestrator even before B's full proposal is ready.
3. If A calls Reserve space during this window, it gets “allocation under review.” A does not need to receive a personal interruption first for that check to work.
4. B records a proposal. The orchestrator compares current facts. If B provides better contribution for the relevant capacity and is feasible, it publishes a current policy: B may reserve; A waits. It records notifications addressed to both handlers.
5. B's handler reads the decision, sends or reuses a valid quote, and separately calls Reserve space. Successful reservation creates R-B1 with a five-minute deadline and sends a factual hold confirmation to B. Merely choosing B did not start the timer.
6. B accepts R-B1 within the window. Confirm booking converts that hold exactly once. The allocation-review guard does not block this existing promise.
7. Booking events update the Dashboard and reach the orchestrator, which decides what A's handler should tell A or whether another departure is worth checking.

If A reserved before B's request was recorded, this is a different case: A's hold must be honoured. We do not backdate B's arrival or retract A's commitment to obtain the desired demo outcome.

## 6. Jev's role and remaining integration boundary

Jev is an evidence-assessment tool, not the event router, allocator, or capacity lock. A proposed interface takes a narrow claim/action plus exact evidence references and returns supported, contradicted, or insufficient evidence, with supporting references. This is the desired semantic contract, not a claim about an existing Jev API signature.

Enquiry handlers can use it when interpreting ambiguous shipment instructions or conflicting provider notes. The orchestrator can use it to check that an allocation rationale is supported. Attach results to the evidence revisions they assessed; a passed check does not remain current after those facts change.

Arithmetic, field comparison, capacity, expiry, and transaction rules stay deterministic. Purely structured fixtures test orchestration but do not by themselves demonstrate Jev's value; at least one later scenario must contain genuinely ambiguous or conflicting evidence rather than manufacturing complexity in the arithmetic.

The actual Jev integration/API, model provider, and agent framework are not selected by this plan. A Python backend, SQLite, asynchronous session workers, and a live frontend stream are a suitable deployment baseline; no multi-service infrastructure is required.

## 7. Feedback loops, failure behavior, and verification targets

- Material customer/evidence/proposal/capacity changes trigger review. Unchanged reads, progress entries, delivery acknowledgments, and the orchestrator publishing its own routing decision do not reopen the same review endlessly.
- A read is not a new fact. Quote delivery is an observable event but does not reopen allocation review if it merely publishes an already-recorded proposal; genuinely changed commercial terms do. A quote event never counts as a reservation event.
- Deduplicate commands/events; persist notifications before acknowledging delivery. A retry cannot reserve or book twice.
- If orchestration fails, new reservations remain blocked with a visible reason. Existing holds can still be accepted or expire. Do not silently bypass policy.
- Proposal freshness, allocation freshness, and customer-message freshness are separate: avoid freezing price-only quoting on an unrelated enquiry's change.
- Replay case 1 with B arriving during A's model call and immediately before its reservation attempt. Both must prevent an outdated A reservation.
- Prove that an outdated orchestrator result cannot clear a newer review guard.
- Prove that A can send a quote while blocked from reserving, and that selecting B does not itself consume space.
- Prove that acceptance during a new review honours B's existing hold, and that five-minute expiry releases only an unaccepted reservation.

These are implementation acceptance targets. No application behavior has been implemented or exercised by this planning task.
