# Forwarding Desk — Freight Forwarder

Connected React + TypeScript application with Dashboard, Chats, Events and Live agents. Django + Django Ninja + PostgreSQL own the freight ledger; a separate LangGraph worker produces real model responses. The existing dark-teal operational design is preserved.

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
- All pages share `GET /api/state`; SSE `/api/events/stream` state notifications and heartbeats refresh that snapshot. The stream cursor includes current-run orchestrator inbox and addressed-notice changes, without a second frontend polling loop. Heartbeats also reveal expired worker liveness after a crash. Connection failures leave the last fetched ledger visible and labelled stale, with a manual refresh action.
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

## Live agents observer

Open **Live agents** at `#/orchestration` in a second browser tab before sending messages in **Chats**. This internal, read-only page uses the existing provider snapshot. It can show private coordination and restriction reasons; it does not put those reasons or another customer's information into customer chat.

The diagram includes enquiries whose chat contains a non-seeded message, including their later held or booked outcomes. Seed-only historical commitments stay on Dashboard rather than appearing as active demo nodes. Native **Details** disclosures retain full waiting reasons, record IDs, terms and private policy reasons; restriction targets and actions stay visible.

- An incoming envelope proves that a persisted event has an actual orchestrator inbox WorkItem. It means received or queued, not that the model has read or understood it.
- A red decision pulse marks an actual newly added or changed `wait` or `needs_evidence` restriction in `policy.published`. Clearing a restriction is neutral feedback, not a grant, hold or booking. Summary-only publications need no restriction pulse.
- An outgoing envelope exists only for a real `orchestrator.notice` WorkItem and travels to that notice's addressed enquiry. An ordinary customer message directly waking its own handler is not orchestrator direction.
- Signals keep stable record IDs and immutable `observedAt` creation times for ordering. `at` is the originating event's simulation time when available, otherwise null. Neither timestamp is an animation timer.
- Opening or reloading establishes a history baseline without replay. Only new signal IDs animate; status updates do not repeat travel. Reset clears playback and baselines the new run. Disconnection stops motion; reconnection and returning from a hidden tab baseline available history instead of replaying missed traffic. Reduced motion keeps static highlights and text, with no moving envelopes or rings.

For an A4/B6 observation, deliberately choose **Competing enquiries** and reset in **Events** only if replacing the shared run is intended. The starting C1 ledger has 24 m³ booked and 6 m³ free. In a new chat, paste:

> Please quote 4 m³ of standard dry cartons from Singapore to Rotterdam, pickup zone Z1, ready 12 October 2026 at 09:00 UTC, for destination warehouse delivery by 20 October 2026 at 18:00 UTC. Please hold space if the shipment is feasible. I have not agreed to book.

While that request processes, create another independent chat and paste the same genuine request with **6 m³** instead of **4 m³**. A and B are operator shorthand for the actual autogenerated chat labels, not privileged agent identities. Answer any genuine clarification in the corresponding chat. Do not inject policy, delay an agent, alter provider certainty or force a winner to obtain a visual.

There may be no restriction or addressed notice. If A already holds space, its valid commitment stays protected; B cannot displace it. Quotes consume no capacity, customer hold consent is not booking acceptance, and holds normally last five simulation minutes. Only the actual ledger establishes a hold or booking. The observer records what happened, not whether the model made the best decision. These instructions are an operator workflow, not a claim that a new A4/B6 model run has been exercised.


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
| Competing enquiries | C1: 24 m³ booked, 6 m³ available | Submit independent complete requests. Supported equivalent facts receive confirmed evidence; actual timing and commercial assessment determine any restriction or hold. No competing hold is preseeded. |
| Capacity recovery | C1: 25 + 3 m³ booked, 2 m³ available | Submit a 4 m³ request, then cancel the 3 m³ booking. Observe real re-evaluation and, if reserved, accept the named hold in chat. |
| Booking confirmed | C1: 25 + 4 m³ booked, 1 m³ available | Inspect seeded quote/converted-hold history and advance past its old expiry. Confirmed capacity stays booked. |
| Collection delay | C1: 25 m³ booked; C2 empty | Submit an enquiry, then move the actual C1 collection arrival beyond cutoff while it is still uncommitted. The agent must assess a feasible departure within the customer's deadline. Existing holds remain protected. |

Dates are UTC, money is integer USD cents internally, and volume is m³. Service includes collection, consolidation and transport to the destination warehouse; customs, duties, insurance and last-mile delivery are excluded.

## Boundaries and verification

This is a local operator demo, not authenticated production freight software. No payments, uploads, guided shipper intake, carrier marketplace or real collection-provider integration are introduced. The seeded provider supplies evidence; the configured model and LangGraph worker make decisions.

The `ui/demo-polish` pass built successfully with `npm run build` (TypeScript and Vite). Chromium checks covered the live read-only chat layout and controlled API-snapshot states for submission, working, waiting, idle, error, offline and disconnection; chat switching, keyboard send, draft preservation during a send, long waiting details, reduced motion, and 320px/390px/desktop layouts were exercised. Dashboard navigation and opening/cancelling the reset dialog were also checked. No backend code, actual freight mutations or model scenario runs were needed for this cosmetic pass. This is browser/UI evidence, not proof of a complete freight-agent workflow or real-device animation performance. Existing images in `.impeccable/review/` document the earlier visual design.

The integrated Live agents pass completed 136 backend tests and the frontend production build. The existing `test_model_projection` setup now creates agent sessions before capturing its snapshot. These automated checks cover implementation behavior, not model judgment.

The parent ran the real `gpt-6-luna` worker against an isolated database with API port 8001 and UI port 5473. Sending A4 then B6 with actual hold requests resulted in A holding first; its hold stayed protected. A separate fresh, quote-only A4/B6 run produced an actual policy wait for A, an addressed notice only to A, then a restriction clear and another notice to A. Browser observation captured a red pulse without outbound travel for the policy, and outbound travel only to Shipper A without a red pulse for the notice. Ordinary events produced no outbound travel. This does not establish that B beat A.

Separate controlled UI and playback checks covered initial-history baselining, a 78-signal burst retained with two older signals skipped, status-update deduplication, reconnect, hidden-tab return, reset and a 390px layout. Reduced-motion browser inspection reported zero envelope animations. These lifecycle checks establish rendering/playback behavior, not additional LLM decisions or real-device animation performance.

`PRODUCT.md` captures product scope; `UI-PLAN.md` describes the current page/provider contract. `DESIGN.md` and `.impeccable/design.json` retain the visual system. `FreightProvider`, `useDesk()` and `useFreight()` centralize API state and asynchronous actions; `src/domain.ts` follows the [HTTP implementation contract](../docs/implementation-contract.md).
