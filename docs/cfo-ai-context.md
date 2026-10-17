# Forwarding Desk — product and AI-agent context

## How to use this brief

Use this as background when discussing our product, agent design, business value, and potential commercialization. It describes the current repository, not a claim of production adoption or proven financial results. Separate implemented capabilities from hypotheses and recommendations. Do not invent customers, revenue, traction, pricing, or measured ROI.

## 1. Product in one paragraph

**Forwarding Desk is an AI-assisted freight-forwarding and consolidation desk.** A shipper describes a shipment in ordinary chat. A persistent enquiry agent interprets the request, investigates available departures, communicates options, and uses business tools to quote, temporarily reserve capacity, and confirm a booking. A central allocation agent coordinates competing enquiries against shared capacity, current operational evidence, deadlines, and existing commitments. The database—not an agent's words—determines whether space is actually reserved or booked.

**Current maturity:** a working local demonstration with real model-driven agents and a persistent freight ledger. Shipment data and collection-provider evidence are synthetic. This is not yet a public, multi-tenant logistics service or a complete freight-management platform.

## 2. Problem and intended value

A consolidating forwarder has limited space on each departure and several potential shipments competing for it. Customer requests, collection feasibility, costs, cancellations, and deadlines can change while conversations are still in progress.

The product addresses a coordination problem, not just message drafting:

- Interpret free-form requests without inventing missing shipment facts.
- Keep several customer conversations moving independently.
- Distinguish a price offer from an actual capacity commitment.
- Reconsider allocation when evidence or availability changes.
- Preserve existing promises rather than displacing them for a more attractive opportunity.
- Give truthful answers when a shipment is infeasible or space is unavailable.

The commercial objective is **better incremental contribution from available departures, subject to operational feasibility and commitments**—not maximum utilization at any cost.

Potential benefits include less manual coordination, faster responses, fewer conflicting promises, and better use of recovered capacity. These are value hypotheses; this brief does not establish measured improvements.

## 3. End-to-end flow

1. The customer sends a message. Receipt is persisted before agent processing.
2. Their enquiry agent records only supported requirements: origin, destination, volume, pickup zone, readiness, delivery deadline, and any stated budget or response deadline. Missing decisive information triggers clarification.
3. Business tools fetch collection evidence and calculate assessments for all matching departures, including rejected options. Unsupported lanes are not silently replaced with available ones.
4. The central allocator considers current enquiries, derived contribution, feasibility, deadlines, and capacity. It publishes allocation policy and selects which enquiry agents to notify.
5. The enquiry agent may send a quote without reserving space. To acquire a hold, it must pass the current policy and transactional reservation checks.
6. Customer acceptance of a valid hold can convert it to a booking. The customer's recorded receipt time matters, not when the model finishes processing.
7. Material changes—such as a cancellation, collection delay, or expired hold—trigger relevant re-evaluation. Agents wait for new evidence or events rather than repeatedly polling unchanged conditions.

## 4. Agent roles and authority

### Enquiry agent: one persistent session per chat

Responsible for understanding and serving its own enquiry. Its tools include requirement updates, preparing options, sending quotes, acquiring or releasing holds, confirming bookings, replying, recording progress, and waiting for an event.

It sees its own customer facts and neutral operational restrictions. It must not disclose competitors, their commercial terms or the allocator's private contribution comparisons.

### Central allocation agent: one shared orchestrator

Responsible for commercial coordination across enquiries. It sees the shared ledger, current assessments, pending inputs, and commitments. It decides allocation restrictions and which enquiries need investigation or notification.

The orchestrator is exception-driven, not a routine approval service or deterministic winner-selection script. It publishes a complete sparse snapshot of actual `wait` or `needs_evidence` restrictions only when warranted. No applicable restriction means no orchestration veto, not guaranteed feasibility. Enquiry handlers own assessment, quotes and hold judgment within actual customer consent. Shipment details alone lead to a quote and a question about a five-simulated-minute hold, not reservation. Explicit initial hold requests need no redundant question; renewal requires fresh post-expiry consent. Hold consent is distinct from booking acceptance. Added, changed and explicitly cleared restrictions atomically notify affected active handlers. Clearing restores discretion, not a commitment.

### Deterministic business layer and worker

Business services calculate prices, costs, feasibility, and capacity; validate ownership and consent evidence; and commit actions transactionally. The worker delivers durable events and addressed work, manages concurrency, and recovers interrupted sessions. It does not make commercial judgments.

**Boundary:** models interpret language and choose actions; code and the database enforce what actions are valid.

## 5. Quote, reservation, and booking are different

| Record | Meaning | Capacity effect |
| --- | --- | --- |
| Enquiry | Customer's shipment request and constraints | None |
| Assessment/proposal | Evidence-backed feasibility, costs, and computed price | None |
| Quote | An issued price and immutable shipment terms, subject to availability | None |
| Reservation | A valid temporary hold against a specific quote and departure | Reduces available space |
| Booking | A confirmed shipment commitment following supported acceptance | Commits booked space |

Important rules:

- Only new capacity acquisition checks applicable current orchestration restrictions, alongside ordinary business safeguards.
- Existing valid holds remain confirmable despite later comparative changes.
- A temporary hold does not require an extra quote-acceptance step; booking requires customer acceptance.
- Default holds last five **simulated** minutes. Business time advances manually in the demo.
- Expired holds require fresh customer interest before renewal.
- An existing hold is not shortened or preempted because a more profitable enquiry arrives.
- A converted hold's old expiry does not release booked capacity.
- Quote validity, hold expiry, delivery deadlines, and deadlines for receiving an answer are separate concepts.
- Duplicate commands and replayed work must not create duplicate commitments. A reset invalidates prior-run work.

## 6. Commercial calculations and financial boundaries

Current demo calculations use USD cents and decimal cubic metres.

- Incremental shipment cost is the sum of collection, handling, and other recorded shipment costs.
- Shipment contribution is selling price minus that incremental cost.
- The reference selling rate is USD 125 per cubic metre, with a minimum shipment contribution of USD 100.
- The computed price is the greater of the reference volume-based price and incremental cost plus minimum contribution, capped by an explicitly stated customer budget. If that cap cannot support minimum contribution, the option fails the contribution check.
- Unknown costs remain unknown; they are not replaced with zero.

These are **demo freight-pricing rules**, not our software's subscription price or a validated market rate. Shipment contribution is not company net profit: it does not establish software gross margin, overhead coverage, cash flow, or accounting revenue recognition. A recorded booking is not evidence of collected cash; payment processing is outside scope.

The allocator uses these derived figures when comparing feasible opportunities. There is no claim of a globally optimal mathematical allocation solver or proven profit uplift.

## 7. Current product surface and demonstration cases

The UI has three pages:

- **Chats:** independent conversations, customer messages, agent replies, and commitments.
- **Dashboard:** enquiries, actual agent progress, and booked/reserved/available capacity.
- **Events:** operator-supplied changes such as cancellations, collection updates, schedule changes, clock advancement, and reset.

One operator impersonates several shippers and injects external evidence. The frontend displays database state, not a separate browser-owned freight ledger or scripted future replies.

The seven current demonstration cases are:

1. Competing enquiries: one enquiry receives a hold and books.
2. The selected enquiry's hold expires and capacity is reconsidered for another enquiry.
3. A competing customer introduces an earlier answer deadline without losing held space.
4. A cancellation restores capacity for a waiting enquiry.
5. A collection delay rules out the preferred departure and prompts a check of a feasible alternative.
6. Collection costs rise before a quote is sent, changing the minimum supported offer.
7. A customer accepts after a hold expires, but another booking consumes the remaining space.

These are scenario definitions, not claims that every model execution succeeds. Current fixtures include Singapore–Rotterdam, Mumbai–Dubai, and Shanghai–Hamburg; the delay scenario adds an alternate departure on the first lane. Lane names are data, not hard-coded agent assumptions. Other stored lanes can use the same schema, but no live carrier network is connected.

## 8. Technical implementation and reliability model

- **Backend:** Django, Django Ninja, and PostgreSQL.
- **Frontend:** React/TypeScript with live updates through server-sent revision notifications and refreshed API snapshots.
- **Agents:** native LangGraph graphs and tools, LangChain's OpenAI integration, and PostgreSQL checkpoints. The default model is configurable; currently `gpt-5.4` with low reasoning effort.
- **Persistence:** durable customer messages, business records, committed events, addressed work, session status, and native graph checkpoints.
- **Concurrency:** different enquiry sessions can run concurrently; each session has at most one active invocation. Database transactions protect commitments and current revisions. No transaction remains open across a model call.
- **Recovery:** interrupted graph work resumes from native checkpoints; command idempotency protects against duplicate business actions.
- **Observability:** visible progress/errors and opt-in local Arize Phoenix traces. Traces include model inputs/outputs and tool activity; keep the collector bound to localhost and treat trace data as sensitive.

These mechanisms constrain failures; they do not make model reasoning infallible or establish production availability guarantees. Tests of deterministic invariants and real-model scenario execution are separate forms of evidence.

## 9. Scope limits

The demonstration models indivisible standard shipments, with volume as the capacity constraint. It does not implement split shipments or a physical packing/weight-optimization engine.

Currently outside scope:

- Real carrier procurement or external logistics-provider integrations.
- Customs, duties, insurance, and last-mile delivery beyond the modeled destination warehouse.
- Payments, invoicing, collections, or a complete accounting system.
- Public authentication, customer-account management, multi-tenancy, or a production deployment.
- A trained demand-forecasting system, validated market-pricing engine, or regulatory decision service.

Do not describe these as available features.

## 10. Commercial information not established

The repository does not establish paying customers, revenue, transaction volume, pilot results, retention, customer acquisition cost, sales cycle, market size, funding, team cost, or software pricing.

An intended user is a freight-forwarding/consolidation desk. The actual buyer, ideal customer segment, willingness to pay, deployment model, and business model remain to be validated.

Possible evaluation measures—not existing results—include response time, manual handling time, contribution per departure, recovered-capacity conversion, booking conversion, invalid-commitment rate, and model cost per completed enquiry. Production analysis would also need hosting, integration/support, and human-exception costs.

## 11. Guidance for downstream analysis

When advising us:

- Treat the current product as a local agentic demonstration with a persistent business ledger, not a proven production business.
- Focus on coordination, contribution-aware allocation, and safe commitments—not simply a chatbot that drafts quotes.
- Separate implemented behavior, intended value, proposed extensions, and unverified business assumptions.
- Ask for missing commercial inputs before calculating forecasts or unit economics. If assumptions are necessary, label them explicitly and use ranges rather than fabricated precision.
- Keep the forwarder's shipment economics separate from our software company's economics.
- Do not present hypothetical ROI, adoption, autonomy, or reliability as measured outcomes.

**Short positioning statement:** Forwarding Desk coordinates customer freight enquiries and shared consolidation capacity through persistent AI agents, while transactional business tools enforce the distinction between an offer, a temporary hold, and a confirmed commitment.
