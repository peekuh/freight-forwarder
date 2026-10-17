# Freight-forwarder demo: component and interaction plan

Architecture contract. Implementation details and verification are maintained in `implementation-contract.md`, `decisions.md`, and the project README. One persistent tool-using enquiry agent owns each chat; one intelligent orchestrator routes evidence and sets allocation policy; deterministic services enforce commitments. Quotes and reservations remain independent.

## 1. Shape of the system

One Django/Ninja backend, one LangGraph worker process, and PostgreSQL support this demo. Native LangGraph graphs and PostgreSQL checkpoints execute and persist the agent conversations; Django transactions own freight state. The existing frontend uses HTTP actions and a live event stream.

There are two kinds of agent session:

- **Enquiry handler:** owns one customer conversation and investigation.
- **Orchestrator/allocator:** understands the current enquiries, decides which handlers need new information, and sets shared allocation policy.

There is no additional intelligent event-monitoring agent and no per-enquiry approval handshake. The dispatcher delivers facts; the orchestrator decides their business relevance. Enquiry agents use the reservation tool, which enforces the latest shared policy atomically.

## 2. Components and responsibilities

### A. Chat and operator inputs — deterministic application code

Receives customer messages, mock-provider updates, cancellations, clock advances, and reset commands.

**Customer messages:** record original text, customer, enquiry and authoritative receipt time. Directly wake that enquiry and record an observable event for the orchestrator. Own unprocessed input prevents stale own action; another customer's pending input creates no global freeze.

**External updates:** apply the selected business change through the appropriate handler. A booking cancellation, for example, changes a booking record; it does not directly overwrite a capacity total.

Record the mutation, relevant allocation revision change and event atomically. Reset changes run identity so old work cannot affect the restored world.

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

**Outputs:** actual current scoped restrictions and safe addressed instructions when a materially changed conclusion or particular reason warrants contact. Ordinary first input, assessment, quotes, holds and expiry require no routine instruction.

A policy snapshot consumes no capacity. Added, changed and cleared restrictions notify affected active handlers atomically. Uninvolved handlers need no notice. Clearing restores local discretion; it does not reserve.

Unknown evidence may justify a particular needs_evidence restriction, but missing competitor assessments do not freeze ready enquiries. Do not infer profitability from selling price alone or wait for hypothetical future competitors.

### D. Shared state — authoritative database, accessed through tools

Contains:

- Domain facts: enquiries, container departures, provider estimates, pricing policy, seeded demand profile.
- Commercial records: separate quotes, reservations, and bookings.
- Working proposals: candidate options, calculated contribution, evidence references, and unresolved facts.
- Allocation state: allocation revision and a complete sparse snapshot of applicable enquiry/container restrictions, with no global review flag.
- Coordination state: agent session summaries, addressed inbox items, waiting conditions, and pending customer messages.
- History: customer messages, short decision explanations, and committed events awaiting delivery.

A model's conversation memory is never the authority for remaining capacity. Figures are derived from confirmed bookings and live reservations.

No agent receives raw SQL or arbitrary-write access. The tool boundary determines which records an agent may read and what validated transitions it can request.

### E. Domain tools and business handlers — deterministic enforcement

These implement quote publication, reservation, booking, release, requirement updates, provider updates, and cancellation. Both agent tools and operator controls call these handlers rather than maintaining separate mutation logic.

**Send quote:** validate own requirements, costs, terms and price validity. Record a price-only quote and customer message without holding space. quote.sent is observable, never an approval gate or allocation revision feedback loop.

**Reserve space:** in one transaction check response-paired model basis and arrived notices, required hold_message_id evidence, applicable current restrictions, own input, fresh terms/evidence, timing, margin, capacity and uniqueness. Missing policy is no orchestration veto, not guaranteed feasibility. Shipment details alone authorize a quote and a hold question. An explicit request or clear consent authorizes an optional hold, not booking. Initial requests need no redundant ask; renewal requires fresh consent.

**Confirm booking:** validate acceptance, reservation identity, agreed terms, receipt time and duplicate processing. Convert held volume once. Later competition or restrictions cannot veto an existing valid commitment.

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

The Dashboard distinguishes working and actual waiting reasons such as customer input, provider evidence, capacity or a particular restriction. Remove global review-pending blocking copy without changing the UI layout. Progress is an observed event or evidence-backed explanation, not a fabricated percentage.

## 3. Sparse restrictions and local ownership

World.policy stores `restrictions`, reviewedAllocationRevision and summary. Each restriction has inquiryId, nullable containerId, action `wait` or `needs_evidence`, reason and optional revisitAt. Publish a complete changed snapshot, preserving unrelated entries. No positive grants, omitted-enquiry denial or aggregate grant validation exist.

Only an applicable current restriction blocks new acquisition through orchestration. Enquiries still check real business feasibility. Expected allocation revision prevents stale policy writes; it is not an approval signal.

Explicit reduced or empty publication clears restrictions and atomically notifies affected active handlers. `revisitAt` requests reconsideration on clock events, never automatic clearing. Clearing creates neither a hold nor a booking.

After expiry, valid fresh interest plus local revalidation may create a new hold without orchestrator publication. Old or missing interest cannot renew. Expiry alone cannot justify a restriction.

## 4. What happens during an in-flight agent call

A model cannot absorb a new prompt halfway through generating. New work goes into its durable inbox. At the next tool boundary or turn, the handler reads the latest notice and state; cancellation of an obsolete call is optional, not the safety mechanism.

- A new B enquiry can make allocation stale without invalidating A's still-correct price quote. Do not discard all A's customer communication merely because B appeared.
- A change to A's own volume or costs invalidates actions based on A's old requirement/evidence revision.
- The reservation tool always checks current shared policy, even when the handler has not yet read the orchestrator's notice.
- The orchestrator cannot publish a decision from an obsolete snapshot.
- Already successful reservations and bookings remain commitments. New evidence may require a surfaced operational exception, not silent rewriting.

No model call runs inside a database transaction. Transactions protect short factual changes; LLM investigation happens outside them.

## 5. Case 1, using these components

1. A's request directly wakes its handler. It independently interprets, assesses, quotes and may hold when warranted. No policy is required.
2. B arrives during processing. Its handler investigates; the orchestrator observes without globally freezing A or issuing routine first-message instructions.
3. If A's basis becomes stale, its reservation intent returns to context and a real model call. This does not await a future notice or positive grant.
4. If actual comparison warrants a restriction before commitment, the orchestrator publishes it against the current revision, preserving unrelated restrictions and atomically notifying affected A.
5. Unrestricted B independently revalidates and may acquire a real hold. Its actual reservation starts the timer, not policy publication.
6. Timely B acceptance converts its valid hold once, regardless of later comparative changes.
7. Subsequent events may warrant particular coordination or explicit restriction clearing. Normal progress does not require policy publication.

If A reserved before B's request was recorded, this is a different case: A's hold must be honoured. We do not backdate B's arrival or retract A's commitment to obtain the desired demo outcome.

## 6. Framework and evidence boundaries

Use native LangGraph StateGraph, MessagesState, ToolNode, tools_condition, and PostgreSQL checkpoint persistence with ChatOpenAI. Do not build a custom LLM tool loop or a parallel transcript/checkpoint system. Django session records represent work delivery and observable status only.

Jev was removed from scope. Enquiry agents interpret customer messages and provider evidence directly; ambiguity must be surfaced instead of inventing facts. Arithmetic, capacity, expiry, field validation, and transactional commitments remain deterministic.

The provider is explicitly seeded/mock freight evidence; model decisions and tool execution are real. Exact dependency versions are pinned in `backend/uv.lock`, and project-root `.env` supplies model access without committing credentials.

## 7. Feedback loops, failure behavior, and verification targets

- Material changes advance allocation revisions for fresh model-basis checks. Unchanged reads, progress, delivery acknowledgments and policy publication do not create self-waking loops.
- quote.sent is an observation, not an allocation gate or reservation event.
- Deduplicate commands/events; persist notifications before acknowledging delivery. A retry cannot reserve or book twice.
- Orchestrator failure does not invent a global block. Existing applicable restrictions remain until explicitly cleared; unrestricted handlers retain local discretion. Surface actual failures.
- Proposal freshness, allocation freshness, and customer-message freshness are separate: avoid freezing price-only quoting on an unrelated enquiry's change.
- Replay case 1 with B arriving during A's model call and immediately before its reservation attempt. Both must prevent an outdated A reservation.
- Prove an outdated orchestrator result cannot overwrite a newer restriction snapshot.
- Prove that A can send a quote while blocked from reserving, and that selecting B does not itself consume space.
- Prove that later comparative changes do not block acceptance of B's valid hold, and that five-minute expiry releases only an unaccepted reservation.

These are implementation acceptance targets. No application behavior has been implemented or exercised by this planning task.
