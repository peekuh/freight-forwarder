# Live implementation contract

Latest decisions: Django + Django Ninja + PostgreSQL; native LangGraph enquiry sessions and one exception-driven orchestrator. Preserve the frontend visual design. Enquiries independently assess, quote and decide whether a hold is warranted. Only an applicable current restriction blocks new capacity acquisition through orchestration. Missing policy is not a business-feasibility guarantee. Existing valid holds remain confirmable.

## Ownership

- Parent: backend/config, backend/core, dependency/setup configuration, integration, README, live verification and final commits.
- FreightDomain agent: backend/freight (models, services, schemas, API, snapshots, seed command, migrations, meaningful regression tests).
- AgentRuntime agent: backend/orchestration (session/work models, LangGraph tool loops, durable event dispatch, worker management command, migrations, runtime docs). Communicate any service-contract changes directly to FreightDomain before editing their files; do not edit their files.
- LiveFrontend agent: frontend implementation and frontend docs. Preserve wireframe, remove local synthetic business authority, use the HTTP snapshot/actions below. Do not modify backend.
- Everyone skips builds/lint/tests/formatters mid-flight. Parent runs integration checks after the slices are ready. No agent commits; parent owns Git.

## Backend layout and conventions

backend/manage.py, config/settings.py, config/api.py, config/urls.py, config/asgi.py; core/models.py has abstract TimestampedModel(created_at,updated_at); core/errors.py exports DomainError(code,message,status=409). Apps freight and orchestration. Prefer ordinary functions, Django transactions/select_for_update, Ninja Schema and ninja.Status with HTTPStatus constants. Do not add authentication to the local operator demo. Restrict dev hosts/origins appropriately; Vite proxies /api to backend port 8000.

All application models inherit TimestampedModel. World is singleton pk=1 with run_id UUID, now aware datetime, scenario_id, revision integer for UI, allocation_revision integer, policy JSON and provider_config JSON. No global review-required state remains. Every asynchronous action carries the captured run_id; stale-run writes fail.

Freight owns Event with numeric id, run_id UUID, kind string, inquiry_id nullable string, payload JSON and dispatched_at nullable datetime. Fact mutations, relevant allocation revision updates and events commit under the World lock. Activity is the human-readable timeline, not every model token. Reads, progress and unchanged results create no self-waking loops.

Freight domain models: Chat (independent, empty allowed), Inquiry (one per chat once first message submitted; requirements initially nullable), Message (sender, text, receipt simulation timestamp, increasing sequence, processed bool), ContainerDeparture, FulfilmentEstimate, Proposal, Quote, Reservation, Booking, Activity, Event, World, CommandReceipt (mutation idempotency). Fields follow docs/freight-forwarder-demo-world.md with separate quotes/reservations. Domain agent may choose reasonable exact internal fields; notify runtime agent early of available models/functions. Frontend must not depend on internal model names.

## HTTP contract

All JSON uses camelCase; IDs are strings. ISO UTC timestamps; money is integer cents; volume is number in m3 backed by Decimal. API prefix /api.

- GET /api/state -> WorldSnapshot (below).
- GET /api/events/stream -> SSE `event: state` whenever the current world or relevant current-run orchestration inbox changes, plus heartbeat. Its revision cursor includes `orchestrationRevision` from relevant WorkItem creation and status updates, excluding heartbeat-only writes. Frontend refreshes GET state through its existing provider; initial SSE connection also emits revision. Use async StreamingHttpResponse under ASGI; no holding transactions while streaming. Failures remain visible.
- POST /api/chats `{runId,commandId,shipper?}` -> ActionResult; entityId is chat ID.
- POST /api/chats/{id}/messages `{runId,commandId,text}` -> ActionResult; persist message/requirements-pending guard/event immediately, do not wait for LLM.
- POST /api/bookings/{id}/cancel `{runId,commandId}` -> ActionResult.
- PATCH /api/estimates/{id} `{runId,commandId,status?,warehouseArrivalAt?,confirmByAt?,collectionMinor?,handlingMinor?,otherMinor?}` -> ActionResult.
- PATCH /api/containers/{id} `{runId,commandId,cutoffAt?,departureAt?,arrivalAt?}` -> ActionResult.
- POST /api/clock/advance `{runId,commandId,minutes}` -> ActionResult. Only manual clock advancement changes business time.
- POST /api/reset `{runId,commandId,scenarioId}` -> ActionResult. Restores seed ledger, no scripted agent replies. Creates new run_id; worker discards old work.

ActionResult: `{ok:boolean,message:string,entityId?:string,runId:string,revision:number}`. Error status 400/404/409/503 with `{ok:false,code:string,message:string}`. All mutations require commandId UUID for idempotency and runId for reset isolation. Frontend follows successful mutation with state refresh; never optimistic-book capacity.

### WorldSnapshot

```
{
 runId, revision, allocationRevision, scenarioId, now,
 agentStatus: {configured:boolean, workerOnline:boolean, model:string, lastError:string|null},
 orchestration: {status:'idle'|'working'|'waiting'|'error'|'cancelled'|'not_started',waitingReason:string|null,restrictions:[{inquiryId,containerId:string|null,action:'wait'|'needs_evidence',reason}],signals:ObserverSignal[]},
 chats: [{id,shipper,inquiryId:null|string,messages:[{id,sender:'shipper'|'forwarder',text,at,quoteId?,reservationId?,bookingId?,source:'customer'|'agent'|'system'|'seed'}]}],
 inquiries: [{id,chatId,shipper,volume:number|null,origin:string|null,destination:string|null,status:'open'|'waitlisted'|'quoted'|'reserved'|'booked'|'closed',containerId:null|string,summary,responseDueAt?:string,agentState:'idle'|'working'|'waiting'|'error',waitingReason?:string}],
 containers: [{id,route,origin,destination,capacity,booked,reserved,available,cutoffAt,departureAt,arrivalAt,status:'open'|'closed'|'departed'}],
 quotes: [{id,inquiryId,chatId,shipper,containerId,origin,destination,volume,priceMinor,issuedAt,validUntil,departureAt,arrivalAt,status:'sent'|'superseded'|'withdrawn'}],
 reservations: [{id,quoteId,inquiryId,chatId,shipper,containerId,volume,createdAt,expiresAt,status:'active'|'converted'|'released'|'expired'}],
 bookings: [{id,inquiryId:null|string,shipper,containerId,volume,priceMinor,status:'confirmed'|'cancelled',quoteId?,reservationId?}],
 estimates: [{id,inquiryId,containerId,status:'provisional'|'confirmed'|'unavailable',warehouseArrivalAt,confirmByAt,collectionMinor,handlingMinor,otherMinor,revision}],
 activities: [{id,inquiryId:null|string,containerId?:string,at,kind:'evidence'|'decision'|'action',title,detail,source:'seed'|'system'|'agent'|'operator'}]
}
```

Estimate timing and cost fields may be null when evidence is unknown. Partial PATCH requests preserve omitted values; they do not convert unknown evidence to zero or epoch dates.

Selected UI page/chat/inquiry and unsent drafts stay in frontend state. No authoritative world localStorage, no createSeed fallback, no fake agent replies. Initial/failed/disconnected states explicit. Scenario identifiers remain competition, recovery, booked, collection-delay, with updated descriptions.

### Read-only orchestration observer

`Live agents` at `#/orchestration` renders the required `WorldSnapshot.orchestration` through `useFreight()` and the existing provider. `useDesk()` supplies connection/errors. It adds no authoritative store, polling loop, business mutation, model prompt or fixture behavior. Internal policy reasons remain internal; they are not copied into customer chat.

Diagram nodes include enquiries whose chat has any message with `source !== 'seed'`, including later live booked outcomes. Seed-only historical commitments remain on Dashboard and are identified as omitted from the diagram. Native Details disclosures retain long waiting reasons, IDs, terms and policy reasons without hiding the restriction target/action.

`ObserverSignal` is a discriminated union. Every variant has `id:string`, `at:string|null` and `observedAt:string`. `at` comes only from an originating persisted Event's simulation timestamp when available; otherwise it is null, never current world time. `observedAt` is immutable persisted creation time in UTC. Return all matching current-run signals ordered by `observedAt`, then deterministic ID.

- `{kind:'event_received',eventKind:string,inquiryId:string|null,status:'queued'|'running'|'done'|'error'}` comes from an actual orchestrator WorkItem with an originating Event. ID is `inbound:<workItem.id>`. It proves inbox receipt, not model review.
- `{kind:'policy_published',changes:{inquiryId:string,containerId:string|null,action:'wait'|'needs_evidence'|'cleared'}[]}` comes from an actual `policy.published` Event. ID is `policy:<event.id>`. Compare the persisted restriction snapshot with the preceding publication in the current run. Added or changed restriction entries pulse red; cleared entries get neutral feedback. A summary-only publication may have no changes. Current restrictions come from authoritative world policy.
- `{kind:'notice_sent',inquiryId:string,instruction:string,status:'queued'|'running'|'done'|'error'}` comes only from a non-cancelled enquiry WorkItem whose payload kind is `orchestrator.notice`. ID is `notice:<workItem.id>`. Only this fact creates outbound envelope travel to the exact recipient. Direct customer input is not an orchestrator notice. Instructions are safe addressed operational text, not raw other-customer transcripts or model reasoning.

Initial history is a baseline, not a replay. Later snapshots enqueue each new stable ID once in observation order; WorkItem status changes do not repeat travel. Reset clears playback and baselines the new run. Disconnection cancels motion; reconnect and return from a hidden tab baseline available history without replaying unattended traffic. Reduced motion uses static highlights and text instead of travelling envelopes and rings. Current restrictions and ledger commitments remain visible independently of playback.

Restriction clearance grants nothing and creates no hold. Quotes remain independent, new holds require actual customer consent, existing valid holds remain protected and confirmable, and default holds last five simulation minutes. Nothing selects an A4/B6 winner or delays one handler for a visual. See the [frontend operator steps](../frontend/README.md#live-agents-observer) for observing actual requests in two tabs. Those instructions do not claim a new live-model scenario was exercised.


## Freight service contract used by orchestration

Expose public service functions returning JSON-safe dicts (or documented Django objects where specified). Each mutation is run-scoped and transactional. Names and keyword parameters are the integration contract; extra optional parameters allowed. Runtime owns its prompts/graphs, not domain facts.

- get_world() -> World model; snapshot() -> WorldSnapshot dict (also callable without request).
- get_agent_context(run_id, inquiry_id=None) -> JSON-safe facts. Global context includes proposals, outstanding assessments, handler states, internal policy rationale, pending inputs, and allocationRevision. An enquiry receives only its own facts plus neutral operational eligibility/revisit timing; comparative commercial rationale stays internal.
- update_requirements(run_id,inquiry_id,message_ids,changes,summary,interpretation='requirements') -> dict. The sparse Pydantic patch exposes volume, origin, destination, pickupZone, cargoReadyAt, latestDeliveryAt, responseDueAt, budgetMinor, waitlistOptIn, and status. No default lane or location names in the tool schema. Explicit references to current route codes can be resolved from world data, not prompt constants. Record new customer constraints before commercial conclusions; omitted fields preserve existing data.
- `interpretation='hold_request'` records actual customer consent to a temporary hold in existing Message.interpretation. Shipment facts alone are not consent. A clear yes to the agent's hold question or an explicit initial request is sufficient; do not ask twice. `renewal_request` records fresh post-expiry hold intent, and `quote_acceptance` records acceptance of the exact current quote with a booking request. Record real intent alongside requirement changes, or correct a previously processed misclassification with `changes={}`. Acknowledgements and status questions are not hold consent. No entity or schema migration is needed.
- prepare_options(run_id,inquiry_id) -> `{estimates,proposals}`. The model-facing tool refreshes provider evidence and every matching departure's deterministic feasibility/price/contribution assessment together. Record rejected options too, so an allocator does not deadlock waiting for the assessment of an already-known unsuitable departure. This neither selects a winner nor holds capacity.
- `ensure_estimates` and `record_proposal` remain domain operations reused by `prepare_options`, not separate model tools. Missing endpoints yield no inferred options. Matching is directional; unsupported pairs never fall back to seed data. Prices and margin checks remain ordinary code.
- send_quote(run_id,inquiry_id,container_id,command_id) -> quote dict. Uses current recorded proposal and immutable terms; subject-to-availability message persisted; no allocation guard or capacity mutation. Idempotent.
- reserve_space(run_id,inquiry_id,quote_id,command_id,hold_message_id) -> reservation dict. Both initial and renewed holds require an actual processed customer message from the same run, chat and customer with recognized hold intent. Quote-linked consent must match the current quote; an explicit prequote hold request may authorize the initial hold. Renewals require fresh post-expiry consent, not the original request. Atomically check consent, fresh own evidence/terms, pending inputs, current restrictions, capacity, deadlines, margin and uniqueness. Replay existing receipts first. Expected business blocks end the enquiry turn using a native LangGraph Command with the exact failed tool result. Quote sending stays independent.
- confirm_booking(run_id,inquiry_id,reservation_id,message_id,command_id) -> booking dict. Validates customer evidence, quote terms and receipt-before-expiry, without reapplying new-acquisition restrictions. Duplicate safe.
- release_reservation(run_id,inquiry_id,reservation_id,message_id,command_id) -> dict. Authorized decline only; no preference preemption.
- send_reply(run_id,inquiry_id,text,command_id) -> dict. Persist a real reply and activity without an allocation-material revision change. Do not fake quote/reservation records.
- publish_policy(run_id,expected_revision,restrictions,summary) -> dict. Publish a complete sparse snapshot of actual current restrictions, preserving unrelated entries. Each entry has inquiryId, containerId or null, action `wait` or `needs_evidence`, reason and optional revisitAt. Empty restrictions clears all. No positive grants, omitted-enquiry denial, aggregate permission validation or requirement to classify every enquiry. The model tool also takes `notifications: [{inquiry_id, instruction}]`. Added, changed and cleared restrictions require safe addressed notifications for affected active handlers in the same transaction. Reasons stay private; clearing restores local discretion and creates no commitment.
- record_progress(run_id,inquiry_id,title,detail,kind='decision') -> dict; no allocation-material change.

Domain errors are typed DomainError from core.errors. The runtime tool wrapper turns these into structured tool results, not fabricated success. Domain agent should communicate any necessary signature adjustments to runtime agent before implementation diverges.

## Orchestration contract

Use LangGraph StateGraph with tool execution nodes and ChatOpenAI.bind_tools, or supported current LangGraph equivalent; inspect current docs. Persist graph conversation/checkpoints in PostgreSQL using langgraph-checkpoint-postgres. Scope thread IDs by run UUID + inquiry/orchestrator. No in-memory-only session substitute. No Jev, no OpenAI Agents SDK.

Own models: AgentSession (run_id, kind, inquiry_id nullable, status, waiting_reason, last_error, heartbeat_at) and WorkItem (session, event_id optional, payload, status, unique deduplication key). Provide `runtime_status()` -> configured/workerOnline/model/lastError; domain snapshot may import this lightweight function. Provide management command `run_agents` with a persistent dispatcher and worker loop. Ordinary worker code delivers known chat inputs directly; external events go to intelligent orchestrator, which chooses relevant recipients using `notify_inquiry` tool. At most one active turn per session, different sessions concurrent. Recover work after worker restart; ignore stale-run writes.

`notify_inquiry` takes a recipient and safe operational instruction, not a global commercial reason. `WorkItem.payload.instruction` survives `model_delivery` for orchestrator notices. Raw external-event instructions and historical private reasons are not forwarded. On an instruction to refresh evidence, the handler calls its existing `prepare_options` tool even when policy says wait; no new graph stage, agent, or automatic backend recomputation is added.

WorkItem is the immutable, recipient-scoped, current-run addressed alert log. Before every actual enquiry model call, read current authoritative own facts and every newly addressed safe instruction under World, even when the UI revision has not changed. Supply native `work-{id}` HumanMessages with reducer deduplication. Record `context_basis` as allocation revision and own notice frontier. Persist `reviewed_basis` only with the successful AIMessage returned from that exact supplied snapshot. Loading a notice is not completion of its WorkItem.

At the actual `reserve_space` tool, use native ToolRuntime state, not model arguments, to check that basis. In one short World-locked transaction, validate the run, delegate an existing receipt replay to the unchanged domain service first, and otherwise compare current allocation revision and own notice frontier before calling domain reserve. A missing or stale basis returns correlated `review_context_changed` without a waiting reason. Existing graph edges load fresh context and make a real model call. A guard stamp is not model reassessment. No transaction spans a model call. Existing holds remain confirmable during review, and quotes remain independent.

Every added, changed or cleared restriction requires addressed operational guidance for its affected active handler in the same policy transaction. Missing guidance is a correctable delivery validation error. Uninvolved handlers need no notice. A clear is not an instruction to reserve.

The policy tool's `restrictions` are typed records with inquiryId, containerId, action, reason and optional revisitAt. Only `wait` and `needs_evidence` are valid actions. Validate the expected allocation revision against stale writes. `revisitAt` schedules reconsideration on clock events, never automatic clearing. Explicit publication of a reduced or empty snapshot clears restrictions.

Incoming customer input directly wakes its enquiry and can be observed by the orchestrator. The handler interprets its own input, refreshes options and quotes independently. For details-only requests, send the quote and ask whether the customer wants a five-simulated-minute hold. Reserve only after actual consent; an explicit hold request needs no redundant question. Hold consent is not booking acceptance. Exact current-quote acceptance with a booking request may authorize the necessary hold and booking steps. The orchestrator observes quote.sent and ordinary progress without routine policy publication or first-message instructions. It contacts handlers only for a materially changed conclusion or particular reason. A real comparative restriction may prevent an uncommitted acquisition; it cannot revoke an earlier hold. Missing competitor assessments or raw pending OTHER input create no global freeze. No transaction spans a model call.

Expiry is information, not an orchestrator veto. Fresh post-expiry customer hold consent and revalidated available space can support a new reservation ID without policy publication or approval. Missing or old consent cannot renew. When actual candidate consent exists, missing hold_message_id or missed classification is runnable correction, not a reason to await another message forever. Absent consent requires asking, not reserving or seeking orchestrator approval.

The earlier restriction-only cutover used a data-preserving Django migration to remove positive grants and the obsolete global review field. That migration is historical, not a requirement for customer-confirmed holds. This consent change uses existing Message.interpretation and requires no new entity or migration. Preserve runs, raw events, messages, quotes, existing holds, bookings and native histories; do not reset, reprice or release existing commitments.

Ensure inbound acceptance is resolved before that reservation's expiry reallocation if its receipt was earlier. Domain and runtime owners must agree mechanism, keeping acknowledgement and booking distinct. Starting fixture seeds commitments/evidence only, never prewritten future agent decisions.

## Seed behavior

The schema supports arbitrary lane/departure data without a Route or Location subsystem. Current fixtures include C1 on Singapore→Rotterdam, C3 on Mumbai→Dubai, and C4 on Shanghai→Hamburg; these names occur in seed data, not runtime assumptions. Collection-delay also includes alternate C2 on C1's lane. Schedules use the simulation's October horizon; original C1 commitment totals are unchanged. Missing origin/destination, volume, readiness, or delivery deadlines require customer evidence. Case/whitespace normalization may match an explicit pair; unsupported geography does not get silently rewritten.

- competition: existing booking 24 m³ and 6 m³ free. Complete supported enquiries have confirmed evidence regardless of identity or arrival order. Introduce B manually through ordinary chat while A processes. If A commits first, its hold is protected. Never await future competitors or alerts to stage a preferred result.
- recovery: bookings 25 + 3 m³. Actual capacity blocks A's 4 m³ until cancellation of the historical 3 m³ booking releases room. Observe reassessment without an A nudge.
- booked: seeded bookings 25 + 4 m³ with historical quote, converted hold, and clear seed provenance. Expiry does not subtract again.
- collection-delay: C1 has 25 m³ booked, C2 is empty. Both plans initially have confirmed evidence for complete supported requirements. The operator may submit a real C1 warehouse arrival update from 14:00 to 18:00 past the 16:00 cutoff during processing. An uncommitted plan may be replaced by feasible C2 with customer consent. Never move an existing hold to stage the scene.

Across every fixture, facts govern eligibility. Names, IDs, creation order, scenario labels, driver roles, and scheduling cannot change provider certainty or feasibility when relevant facts are equal. Delete all first-enquiry provider switches and captured first-inquiry IDs. Preserve genuine missing requirements, unsupported zones, operator estimate overrides, capacity, dates, and protected commitments. No demo pause, hidden delay, special cost-pending profile, or forced customer wait instruction may manufacture a scene. New defaults apply to fresh worlds, not silent rewrites of persisted operator evidence. See [Fixture integrity](fixture-integrity.md).

Existing live records migrate without a reset: legacy known lane facts are backfilled, historical quotes retain their terms, and additional lane departures are added as data. No compatibility `Inquiry.route` remains. The customer agent receives a separate current `availableRoutes` discovery list, but only matching `candidates` for known endpoints.

## Verification and docs

Keep meaningful domain tests for concurrency/capacity, idempotency, stale policy, reset isolation, quotes while blocked, and receipt-time acceptance. Parent exercises live API/model/browser after integration. Report real model calls vs deterministic tests distinctly. Parent owns root README, environment example, final runtime startup, and Git commits. Frontend docs must reflect real connected behavior, not claim unsupported features. All secrets remain ignored.
