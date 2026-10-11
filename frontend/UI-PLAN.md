# Freight-forwarder frontend integration

## Scope and visual direction

The existing three-page React application is connected to the real Django/Ninja/PostgreSQL freight backend and LangGraph worker. This replaces the earlier browser-only business-world scope. The authoritative data contract is [implementation-contract.md](../docs/implementation-contract.md), not a second frontend business model.

Preserve Operate-mode visual design: 208px dark-teal desktop rail, warm workspace, compact native controls, proportional booked/reserved/available strip and quiet borders. At 760px navigation becomes a compact top rail and content stacks. Keep independent conversation scrolling and a reachable composer. No KPI tiles, maps, decorative analytics, new shipper forms or automatic sample replies.

## State and HTTP boundary

`src/domain.ts` defines the camelCase `WorldSnapshot`, separate `Quote` and `Reservation` records, `ActionResult`, formatting and fixture descriptions. `FreightProvider` fetches the server snapshot and overlays only local page, selected chat/enquiry and drafts. It does not own capacity accounting, enquiry extraction, expiry processing or agent decisions. No world localStorage and no local seed fallback.

Estimate timing and cost fields may be `null` when provider evidence is genuinely incomplete. Formatters display Unknown, forms retain unknown blanks as omitted PATCH fields, and cutoff comparisons run only for known arrival times.

`useDesk()` gives the shell nullable loading-state data, page, actions, connection status, errors and pending targets. `useFreight()` gives the same context with a loaded `FreightState`; pages are mounted only after a snapshot exists. Hash routes retain browser back/forward behavior.

- Initial `GET /api/state` loads the ledger.
- `/api/events/stream` SSE state notifications, heartbeats and connection establishment refresh `GET /api/state`; concurrent refresh requests are coalesced, with a queued refresh when another event arrives during a fetch. Heartbeat refreshes expose worker-offline status even after a crash without another fact mutation.
- All mutation actions return `Promise<ActionResult>`, send a fresh UUID `commandId` and captured server `runId`, and refresh the ledger after acknowledgement. No optimistic message, hold, booking or capacity records are inserted.
- A failed or ambiguous mutation remains visible; the UI does not claim success without acknowledgement. The current server snapshot is refreshed to allow the operator to inspect the actual result before trying again.
- Each chat's message submission is independently pending. New local draft text entered during a request survives its acknowledgement. Sending never waits for the model.
- A changed server run clears local drafts and selection. New-chat selection changes only after server acknowledgement.
- Vite dev and bundle-preview servers proxy `/api` to `http://localhost:8000`.

## Page responsibilities

### Chats

Conversation list, selected transcript and free-text composer retain existing placement and styles. The list shows enquiry state and independent draft markers. Every message exposes its actual source; only `source: seed` is labelled seeded history. The selected enquiry shows working, waiting, idle or error status and its waiting reason when supplied.

Quote panels show immutable price, volume, departure, arrival and price validity with explicit no-hold wording. Separate reservation panels show reservation ID, linked quote, volume, deadline and booking conversion/cancellation if present. Customer acceptance is typed into chat; the UI never translates text into a local booking. Server messages and snapshots expose the result.

### Dashboard

Container panels consume server-provided capacity numbers directly. No optimistic reservation, duplicate converted hold or client clamping of negative availability. The enquiry table distinguishes open, waitlisted, quoted, reserved, booked and closed states. Selecting an enquiry shows its server summary, quotes, active holds, fulfilment evidence, persisted activity and agent state. Shared allocation review is visible without implying existing holds cannot be accepted.

### Events

Four existing modes remain: booking cancellation, fulfilment-estimate edit, container-schedule edit and manual clock advance. Forms validate the existing native UTC and whole-cent inputs before sending real asynchronous actions. Current facts remain server facts; `ActionResult` supplies the latest acknowledged outcome. Submit buttons indicate per-target pending state.

The manual-clock action alone advances simulation business time; default holds last five minutes or a shorter provider confirmation window. Server receipt-time rules and expiry processing govern capacity, not browser timers. Reset confirms replacing the shared server run with one of four fixtures, including other connected browsers, and removes unsent local drafts. No force-quote, reply scripting, fixture editing or direct capacity edits.

## Starting fixtures

All seed clocks start at 12 October 2026, 09:00 UTC. Competition starts with 24 m³ booked and no seeded competing hold; recovery starts with 25 + 3 m³ booked; booked starts with 25 + 4 m³ and coherent historical quote/converted hold; collection-delay starts with 25 m³ on C1 and empty C2. Submit real customer messages for future enquiries and decisions. Seeded provider evidence is deterministic; allocation and replies are produced by the configured real model.

## Failure states and verification handoff

Initial loading, unavailable state, disconnected SSE, stale snapshot, missing model configuration, offline worker, agent error, pending submissions and failed actions must remain honest and visible. Last-known data stays readable during connection failures, explicitly marked as such; no synthetic business state appears as a recovery path.

The parent integration pass should run the TypeScript/production build once and exercise the connected system: independent chat drafts and concurrent sends, real agent replies/progress, separate quotes/holds, server capacity, cancellation/recovery, evidence/schedule edits, five-minute expiry, booking persistence after old hold expiry, all four fixture resets, stale-run rejection and disconnected/backend/worker failures. Inspect preserved desktop and narrow layouts. No build, tests, lint, formatter or runtime smoke was run by the frontend worker during implementation. Earlier visual captures are references only.
