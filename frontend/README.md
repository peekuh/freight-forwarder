# Forwarding Desk — Freight Forwarder

Connected React + TypeScript application with Dashboard, Chats and Events. Django + Django Ninja + PostgreSQL own the freight ledger; a separate LangGraph worker produces real model responses. The existing dark-teal operational design is preserved.

## Run

Requires Node.js 20.19+ (or 22.12+) and npm. Start the database, Django ASGI server on port 8000, and agent worker as described in the [project README](../README.md). Credentials belong only in the project-root backend `.env`; do not expose them through Vite variables.

From `frontend/`:

```sh
npm install
npm run dev
```

Open the URL printed by Vite (normally `http://127.0.0.1:5173`). Vite proxies `/api`, including the event stream, to `http://localhost:8000`. The UI explicitly reports an unavailable backend instead of substituting a local fixture.

```sh
npm run build
npm run preview
```

`build` runs TypeScript checking and creates `dist/`. Vite's bundle-preview server uses the same API proxy. A deployed static bundle needs its hosting reverse proxy to route `/api` to Django, including unbuffered SSE connections.

## Connected behavior

- Hash navigation supports browser back/forward. Dashboard is the initial page.
- All three pages use `GET /api/state`; SSE `/api/events/stream` state notifications and heartbeats refresh that snapshot. Heartbeats also reveal expired worker liveness after a crash. Connection failures leave the last fetched ledger visible and labelled stale, with a manual refresh action.
- The shell shows actual model configuration, worker-online status, and reported runtime errors. Each enquiry shows working, waiting, idle or error state; the evidence journal shows persisted progress, not fabricated thinking.
- Independent chats accept pasted free text and keep separate unsent drafts. Sending persists the customer message on the server without waiting for the LLM, so other chats and pages remain usable. New drafts typed during a send are not cleared by that send's acknowledgement.
- A waiting enquiry shows a compact status row above the composer. Its **Details** disclosure retains the full server-provided waiting reason without crowding the conversation; it does not imply the agent is still working.
- The transcript shows **Sending your message…** only during submission, then an in-conversation activity indicator only while this enquiry is reported working by a configured, online worker over a healthy connection. Waiting, idle, error and disconnected states never masquerade as typing. The composer and other chats stay usable while the agent works.
- Quotes and reservations are separate records and separate message panels. A quote states immutable price/schedule terms and price validity but consumes no capacity. A reservation shows its own ID, linked quote and hold deadline. Acceptance is typed in chat; only a server booking confirmation establishes a booking.
- A forwarder message with resolved record IDs shows one complete quote, reservation or booking card, not a generated paragraph followed by duplicate cards. Reservation cards include their quoted terms and any current booking ID/status. **Original message** opens the unmodified text for additional caveats. Customer messages, plain replies and messages whose linked records are missing remain visible as text.
- Dashboard capacity uses the backend's booked/reserved/available numbers directly. The client neither optimistically allocates space nor clamps away an overbooking discrepancy.
- Dashboard's **Evidence & activity** disclosure starts closed. Its summary keeps the selected shipper, record counts, agent state and allocation-review status visible. Select any enquiry, including the current one, to open its evidence. Closing it stays closed through live snapshot updates; a new server run starts closed again.
- Open evidence uses one viewport-bounded, keyboard-scrollable region for current facts, every quote and reservation, fulfilment estimates and the full activity history. Long waiting reasons are shortened only in the summary; opening the panel reveals the complete text. **Open chat** remains inside the panel.
- Lanes display snapshot origin → destination endpoints alongside container route codes; unknown endpoints remain explicitly unknown. Quote panels use their own immutable endpoints, not an amended enquiry or the current container schedule. Shipment endpoints are supplied in chat without a new intake form.
- Events submits booking cancellation, estimate and schedule changes, manual clock advancement and selected-fixture reset to the server. Each mutation sends a UUID `commandId` and captured `runId`, awaits `ActionResult`, and refreshes the ledger. Pending actions are visibly disabled per target, not globally across chats.
- Incomplete fulfilment timing or cost evidence is shown as **Unknown**, never as an epoch date or free cost. Estimate edits can leave initially unknown fields blank; the PATCH omits them rather than inventing values.
- Business time advances only through the manual server-clock action. Default reservations last five simulation minutes, shortened by provider confirmation deadlines when necessary. The server owns expiry and receipt-order acceptance; bookings are not counted again as holds.
- Reset requires confirmation, creates a new server run, restores the selected seed ledger and discards local drafts. It affects other connected browsers too; old-run worker actions cannot modify the new run.
- Only explicitly marked seeded messages/activity are historical fixture data. New forwarder messages come from the real worker or recorded system transitions; there are no sample future replies or local decision generators.

The only frontend-owned state is navigation, selection, drafts, form inputs and connection/submission feedback. Freight data is never saved to browser localStorage. Server chats survive a page reload; unsent drafts do not.

## Demo polish and motion

- New messages enter over 180ms using opacity and a small vertical translation. Existing history never replays when switching chats or resetting the world.
- Working/submission dots gently cycle opacity; no fake progress, estimated completion time or thinking transcript is generated.
- Primary chat/event actions have 160ms pointer-press feedback. Navigation, enquiry selection and keyboard focus are not animated.
- `prefers-reduced-motion` disables the added message motion, cycling dots and press transforms; all text and controls remain available.
- The full waiting reason stays in a native keyboard-accessible disclosure, with a bounded scrolling area for long details.
- The selected conversation header displays its full chat ID and a Copy chat ID button. Copy feedback appears beside it; the ID stays selectable if clipboard access is unavailable.

## Starting fixtures

All begin at **12 October 2026, 09:00 UTC**. Select a fixture and reset in Events.
Each fixture also includes independent Mumbai → Dubai and Shanghai → Hamburg departures; the opening commitments below apply to C1 only. Requests must supply their own origin and destination; available services are not assumed to be the customer's lane.

| Fixture | Opening commitments | Operator workflow |
| --- | --- | --- |
| Competing enquiries | C1: 24 m³ booked, 6 m³ available | Submit independent requests; first enquiry collection evidence is provisional. Confirm evidence in Events while another enquiry progresses. No competing hold is preseeded. |
| Capacity recovery | C1: 25 + 3 m³ booked, 2 m³ available | Submit a 4 m³ request, then cancel the 3 m³ booking. Observe real re-evaluation and, if reserved, accept the named hold in chat. |
| Booking confirmed | C1: 25 + 4 m³ booked, 1 m³ available | Inspect seeded quote/converted-hold history and advance past its old expiry. Confirmed capacity stays booked. |
| Collection delay | C1: 25 m³ booked; C2 empty | Submit an enquiry, then move provisional C1 collection arrival beyond cutoff. The agent must assess a feasible departure within the customer's deadline. |

Dates are UTC, money is integer USD cents internally, and volume is m³. Service includes collection, consolidation and transport to the destination warehouse; customs, duties, insurance and last-mile delivery are excluded.

## Boundaries and verification

This is a local operator demo, not authenticated production freight software. No payments, uploads, guided shipper intake, carrier marketplace or real collection-provider integration are introduced. The seeded provider supplies evidence; the configured model and LangGraph worker make decisions.

The `ui/demo-polish` pass built successfully with `npm run build` (TypeScript and Vite). Chromium checks covered the live read-only chat layout and controlled API-snapshot states for submission, working, waiting, idle, error, offline and disconnection; chat switching, keyboard send, draft preservation during a send, long waiting details, reduced motion, and 320px/390px/desktop layouts were exercised. Dashboard navigation and opening/cancelling the reset dialog were also checked. No backend code, actual freight mutations or model scenario runs were needed for this cosmetic pass. This is browser/UI evidence, not proof of a complete freight-agent workflow or real-device animation performance. Existing images in `.impeccable/review/` document the earlier visual design.

`PRODUCT.md` captures product scope; `UI-PLAN.md` describes the current page/provider contract. `DESIGN.md` and `.impeccable/design.json` retain the visual system. `FreightProvider`, `useDesk()` and `useFreight()` centralize API state and asynchronous actions; `src/domain.ts` follows the [HTTP implementation contract](../docs/implementation-contract.md).
