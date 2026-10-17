# Implementation decisions

## Django and PostgreSQL

The user's Django demo guidelines supersede the earlier SQLite suggestion. Django 5.2 LTS owns domain persistence; Django Ninja exposes typed actions and snapshots. PostgreSQL transactions lock the singleton demo World for short state changes. This deliberately coarse lock protects shared capacity and allocation revisions without restricting route data; no lock spans a model call.

## Native LangGraph, not a custom agent framework

The user's explicit framework choice supersedes the initially proposed OpenAI Agents SDK. Enquiry and orchestrator runs use LangGraph's StateGraph, MessagesState, ToolNode, tools_condition, and native PostgreSQL checkpoint persistence. The runtime's Django records carry event/inbox delivery and observable status, not a parallel homemade transcript/checkpoint system.

Every model step receives current authoritative context from a native graph node. Freshness must not depend on the model remembering to call a read tool despite older messages in its thread. The first real-model scenario exposed precisely this failure mode.

The orchestrator's policy tool accepts explicit model-selected notification recipients and records policy plus addressed work atomically. A separate optional notification call was insufficient: the first live run published policies but produced zero handler notifications, leaving both handlers waiting. This change preserves intelligent recipient selection without permitting a successful policy publication to lose its requested wake-ups.

Notifications now separate recipient-specific operational instructions from private policy summaries and decision reasons. The former reaches the selected enquiry model intact; the latter remains in the allocator/observer records. Previously the delivery privacy filter removed the entire notice reason, including the needed assessment-refresh task. The handler still chooses tools and performs the refresh; backend code does not automatically recalculate it. A waiting allocation policy forbids acquiring space, not fetching evidence or reassessing options.

Historical live verification exposed unsupported policy keys after generic domain rejection. Keep native Pydantic validation for the restriction record's inquiryId, containerId, action, reason and optional revisitAt; actions are now only `wait` and `needs_evidence`. Malformed arguments fail before policy or notices are written. Reconsideration conditions belong in reason; a revisit time is not automatic clearing. A customer's request to hold while deciding remains intent unless withdrawn, but booking still requires acceptance.

At the time of the historical compatibility smoke, the ignored project-root `.env` selected `gpt-6-luna` at low reasoning effort through `LLM_MODEL`; the shared example and code fallback were `gpt-5.4`. `LLM_REASONING_EFFORT` remains configurable. Earlier GPT-4.1 runs made invalid allocation judgments or invented a quote-acceptance prerequisite for temporary holds. That approval model also validated aggregate grants, a mechanism removed by the restriction-only correction. Model choice does not replace arithmetic or transaction guards. A compatible non-reasoning endpoint can use an empty reasoning-effort setting.

The Luna switch was exercised in an isolated database through the actual LangGraph worker. A greeting left shipment requirements unknown, and a subsequent Mumbai-to-Dubai enquiry produced a tool-backed 2 m³ quote without a hold or booking. Native response metadata reported `gpt-6-luna`. This was a compatibility smoke, not a rerun of the seven demo scenarios previously exercised with GPT-5.4.

Expected reservation blocks return a native LangGraph `Command` that records the failed tool result and ends the turn. The model must not repeatedly retry a guard that can only change after an external event. Native checkpoint resumption uses `invoke(None)` whenever a checkpoint exists; completion is not inferred from a live snapshot's `next` tuple, and the resumed work ID determines whether another delivery is needed.

Terminal enquiry replies are projected to the public conversation by a native graph node when the turn has not already emitted a successful customer message through its tools. This avoids silently discarding a normal final model answer or duplicating a quote/booking confirmation. Orchestrator conclusions remain internal.

## Quote, reservation, booking

Quote publication never acquires capacity. Reservation is a separate, guarded atomic transition lasting five simulated minutes by default. Confirmation honours the existing reservation and customer acceptance rather than re-running commercial preference. An expired reservation cannot be renewed indefinitely without fresh customer interest.

The customer's deadline for receiving a quote is not their acceptance deadline. A matching quote issued on time can still be accepted afterward while its price validity, provider confirmation window, and supporting evidence remain valid.

Temporary reservations require actual customer hold consent. Shipment facts alone authorize assessment and quotation, followed by a question about a five-simulated-minute hold. An explicit initial hold request or a clear yes to that question avoids a redundant ask. This is distinct from acceptance of the exact current quote with a booking request. Earlier proactive-hold behavior is historical, not the current permission model. Enquiry judgment remains local within consent, actual restrictions and deterministic checks; no orchestrator approval is added.

The model-facing proposal tool does not accept an arbitrary selling-price number. A live run passed the provider's cost as the sale price and falsely classified profitable freight as zero-margin. The domain pricing policy computes price and contribution, incorporating only a genuinely stated customer budget.

## Interpretation and deterministic guards

Customer text is interpreted by its enquiry agent. Own unprocessed input and stale model intent prevent unsafe action, but a competitor's raw input does not freeze the world. The orchestrator observes recorded facts and intervenes only when a materially changed conclusion or particular reason warrants it.

World.policy is a complete sparse snapshot of current restrictions. Entries use `wait` or `needs_evidence`, scoped to an enquiry and optionally a departure. No applicable restriction means no orchestration veto, not guaranteed feasibility. Local evidence, terms, margin, cutoff and atomic capacity checks still decide whether acquisition succeeds.

There are no positive grants or aggregate grant validation. The orchestrator preserves unrelated restrictions when publishing a changed snapshot and atomically notifies affected active handlers of additions, changes and clearing. Explicit clearing restores discretion; it does not reserve space. `revisitAt` requests reconsideration on manual-clock events rather than automatic removal. Ordinary first input, quote publication and expiry do not require policy publication. Quote observation is awareness only.

Requirement updates use a native Pydantic patch with explicitly described fields. A response deadline must be recorded even when the enquiry is already quoted or blocked; business conclusions do not erase newly stated facts. Enquiry contexts and notices expose operational eligibility, not internal comparative allocation rationale; the full rationale remains available to the orchestrator and observer.

Responses tool schemas explicitly use `strict=False` because requirement updates are sparse patches. When `strict` is omitted, OpenAI may normalize optional fields into required fields; this caused a greeting to populate empty strings, zero budget, false consent, and invented dates. Pydantic still validates actual supplied fields locally. LangGraph's native `ToolNode` default returns invalid argument errors to the model for correction while unexpected execution exceptions still fail visibly; no invalid field is silently coerced or dropped.

“Keep the world small” constrains the number of entities and schema concepts, not lane count or customer language. Existing enquiries/departures carry origin and destination directly; no location registry is introduced. Runtime logic uses those data-driven directional endpoints, never seeded location names. Greetings and unknown endpoints create no inferred shipping lane, and unsupported pairs receive an honest no-matching-departure outcome. Multiple unrelated lanes are seeded through the same schema.

Place-name extraction is separate from service scope: generic port/warehouse wording must not create a fictitious different city. Use canonical endpoint labels from current data only when the customer unambiguously names that place; specifically named facilities or different locations require clarification rather than fuzzy fallback.

The model-facing `prepare_options` tool refreshes all matching feasibility assessments, including rejected options, in ordinary transactional service code. A live collection-delay run otherwise deadlocked because the handler selected C2 but omitted the changed C1 assessment that the allocator required. The agent still decides what to quote or reserve; arithmetic and completeness of fetched option evidence do not depend on selective model bookkeeping.

## Events, live UI, and time

Business handlers persist events with their state changes. A deterministic dispatcher delivers them to the orchestrator and explicit per-session inboxes. The frontend receives an SSE revision notification and retrieves the authoritative snapshot. Manual simulation time determines customer deadlines; actual wall time is used only for worker health and model execution. No frontend-only business clock or capacity ledger remains.

## Seeding versus decisions

Starting scenarios seed existing freight commitments and provider evidence. They do not seed future agent responses or select winners. The operator supplies messages and external changes. Live scenarios require the configured model; missing credentials or worker errors remain visible and never trigger fake responses.

The first-enquiry provisional-provider branch contradicted that principle and is rejected across all four fixtures. Complete supported enquiries receive ordinary confirmed evidence independent of identity or receipt order. The operator manually times B or a real provider event while normal asynchronous work continues. An earlier A commitment is protected, not a staging failure to repair. No pause, hidden delay, new cost-pending profile, or forced customer wait instruction is added. See [Fixture integrity](fixture-integrity.md) for the audit and renewed verification requirements.

Existing WorkItem notices are the addressed alert log. Before every actual model call, supply current own facts and newly arrived safe instructions. Persist the exact allocation revision and own notice frontier with the successful AIMessage as `reviewed_basis`. Under the World lock, new reserve intent checks that basis after receipt replay and before the unchanged domain reservation. Stale intent returns `review_context_changed` through native context/model routing. This considers arrived information, never waits for a future alert, and does not claim that a guard query is model reassessment.

Fresh interest after expiry belongs to the enquiry handler. A valid new request and revalidated available space can create a new hold without orchestrator permission; the old hold stays expired. Missing or old interest cannot auto-renew. An earlier valid hold remains protected when a better competitor arrives later. These are ordinary timing outcomes, not failures to force a preferred winner.

The former approval latch is rejected. A new data-preserving migration converts legacy policy entries by retaining restrictions and dropping positive grants, removes the global review flag, advances revisions and emits a run-scoped migration event. It preserves commitments and audit/native history. Historical verification of that approval model is not evidence of the corrected ownership contract.

## Jev removed

Jev was tied to the original hackathon proposal and is not an implementation dependency. Agent interpretation and commercial reasoning remain model-driven; arithmetic, validation, revisions, and commitments remain deterministic.

## Local deployment boundary

One local Django/ASGI server, one agent worker process, the existing Vite frontend, and PostgreSQL. No Redis, distributed broker, container platform, authentication product, or production deployment is promised. The root .env supplies the model key and optional endpoint/model/database settings. Bind local services to loopback.
