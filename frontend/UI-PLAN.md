# Freight-forwarder UI implementation plan

## Scope

Build an interactive UI-only preview in the `frontend` directory. The parent writes the plan and verifies; subagents implement every application file. No backend, LLM/Jev integration, message extraction, business optimization, or full frontend integration. Local UI state is permitted to exercise components, but label it persistently: **UI preview · synthetic data · agent not connected**. Never generate fake agent responses or claim local operations reached a server.

Latest decisions supersede older specs: five-minute default reservations; pasted free-text requests; no forms in the shipper flow; no fixture editor or save-current-world feature. Starting-scenario selection and reset only.

## What each page proves

### Chats

Left conversation list, main selected conversation, fixed composer at bottom of the conversation area. Top heading `Shipper chats` with `New chat`. Each list item has shipper name, latest message preview, plain-language state. Selecting another chat preserves drafts. Messages from multiple chats may be submitted without a global lock. Offer messages are semantically rendered with price, volume, departure, arrival, and expiry, rather than hiding commitments in paragraphs. No offer checkout buttons: acceptance is typed. Since there is no agent, newly sent text is explicitly saved locally and waits for future integration; no timer fabricates a reply. Supplied offer/history messages must be labelled sample content. Status and booking/offer facts can be rendered from selected synthetic scenarios.

### Dashboard (initial route)

Heading `Forwarding desk` with one sentence explaining capacity and commitments. Across the top, show available container departure panels with route, cutoff, departure, and a large three-part proportional volume strip labelled Booked / Reserved / Available. Active reservation owner and expiry are visible. These are data visualizations, not pallet art.

Below, the left/main area is a compact enquiry table: shipper, volume, state, container, latest update. Selecting a row drives the right-hand evidence/activity pane. That pane shows a concise current conclusion and a timestamped sequence of evidence, revision, and action. Distinguish synthetic sample decisions from actual local preview events. `Open chat` takes the operator to the selected conversation. No KPI tiles, revenue trends, map, or invented confidence score.

### Events

Heading `External events` and explicit explanation: these controls modify the local UI preview, not a live agent. Left vertical event selection or a simple grouped form selection; central working form shows target/current facts/new facts; a concise latest-result panel confirms local application.

Four modes: confirmed booking cancellation, fulfilment estimate update, container schedule update, advance manual simulation time. Include starting-scenario selection and a Reset demo action separated from ordinary event changes. Reset uses an accessible confirmation dialog and restores the selected seed including manual clock. No arbitrary capacity editing, force-quote controls, or agent-reply scripting.

## Shell and visual direction

Operate mode: product clarity beats expressive branding. Use a restrained dark teal navigation rail (approximately 208px on desktop), warm near-white workspace, deep ink text, thin quiet borders, little or no shadow, compact standard controls, comfortable reading density. Main content padding approximately 28px desktop, 16px mobile. Dark teal for selection/booked, amber for reserved, pale neutral for free capacity; all require text labels. Errors red only when semantically errors. A clean sans-serif stack, tabular numerals for times/m³/prices. No gradients, illustrations, emoji icons, giant headings, or nested card grids. Use consistent small SVG icons if needed, not decorative icon tiles.

Desktop 1440x900 should show container states and the enquiry decision context together. Chats should keep the composer visible without whole-page scrolling. At 390px, navigation becomes a compact top/stacked control, panels stack, conversation selection remains reachable, and no document-level horizontal overflow occurs. Keyboard-visible focus, labelled fields, proper headings, button types, contrast, reduced motion. Signature interaction: proportional capacity segments change immediately with confirmed local cancellation/expiry; converting reserved to booked must not consume space twice.

This is a code-led utilitarian application, not an aesthetic decision tournament. User explicitly delegated the visual choice. No image assets are needed.

## Component ownership

1. **ShellState agent** owns package/build setup, `src/domain.ts`, `src/PreviewProvider.tsx`, `src/App.tsx`, `src/main.tsx`, `src/styles.css`, shared UI helpers if needed, README, DESIGN.md, and .impeccable/design.json. It is integration owner and may fix cross-page integration issues after siblings finish, but must coordinate before touching their files. Use Vite + React + TypeScript, plain CSS, minimal dependencies. No shadcn requirement. Installs may run once, but skip tests/build/lint/formatters until all agents are done; parent runs final checks.
2. **Chats agent** owns `src/pages/Chats.tsx` and `src/pages/Chats.css` only.
3. **Dashboard agent** owns `src/pages/Dashboard.tsx` and `src/pages/Dashboard.css` only.
4. **Events agent** owns `src/pages/Events.tsx` and `src/pages/Events.css` only.

All page components are default exports with no props, reading the shared context `usePreview` from `../PreviewProvider`. Each imports its own namespaced CSS. Do not edit global styles from page agents. No agent should run build/lint/tests/formatters mid-flight.

## Shared interface contract

ShellState implements these contracts and owns their only TypeScript definitions in `src/domain.ts`. Page agents can begin against this specification without waiting for files. Do not invent second stores or shared types. Coordinate deviations with ShellState, not by editing sibling files.

- `Page = 'dashboard' | 'chats' | 'events'`
- `ScenarioId = 'competition' | 'recovery' | 'booked' | 'collection-delay'`
- `InquiryStatus = 'open' | 'waitlisted' | 'offered' | 'booked' | 'closed'`
- `Message`: `{ id: string; sender: 'shipper' | 'forwarder'; text: string; at: string; sample?: boolean; offerId?: string }`
- `Chat`: `{ id: string; shipper: string; inquiryId: string | null; draft: string; messages: Message[] }`
- `Inquiry`: `{ id: string; chatId: string; shipper: string; volume: number | null; status: InquiryStatus; containerId: string | null; summary: string; responseDueAt?: string }`
- `Container`: `{ id: string; route: string; capacity: number; cutoffAt: string; departureAt: string; arrivalAt: string; status: 'open' | 'closed' | 'departed' }`
- `Offer`: `{ id: string; inquiryId: string; chatId: string; shipper: string; containerId: string; volume: number; priceMinor: number; issuedAt: string; expiresAt: string; departureAt: string; arrivalAt: string; status: 'active' | 'accepted' | 'declined' | 'expired' }` — departure and arrival are immutable issuance snapshots, not references to the container's latest schedule.
- `Booking`: `{ id: string; inquiryId: string | null; shipper: string; containerId: string; volume: number; priceMinor: number; status: 'confirmed' | 'cancelled'; offerId?: string }`
- `Estimate`: `{ id: string; inquiryId: string; containerId: string; status: 'provisional' | 'confirmed' | 'unavailable'; warehouseArrivalAt: string; confirmByAt: string; collectionMinor: number; handlingMinor: number; otherMinor: number }`
- `Activity`: `{ id: string; inquiryId: string | null; containerId?: string; at: string; kind: 'evidence' | 'decision' | 'action'; title: string; detail: string; source: 'sample' | 'local' }` — optional container linkage lets enquiry evidence include related capacity changes without parsing detail text or importing unrelated containers' events.
- `PreviewState`: `{ scenarioId: ScenarioId; now: string; page: Page; chats: Chat[]; inquiries: Inquiry[]; containers: Container[]; offers: Offer[]; bookings: Booking[]; estimates: Estimate[]; activities: Activity[]; selectedChatId: string | null; selectedInquiryId: string | null }`

`usePreview()` returns `{ state, actions }`. Actions:

- `navigate(page: Page): void`
- `selectChat(id: string): void` (select only; caller can navigate separately)
- `createChat(): void` (select new empty chat, navigate chats)
- `setDraft(chatId: string, text: string): void`
- `sendMessage(chatId: string): void` (append current nonempty draft locally, clear draft, create unknown-volume open enquiry if needed, never fabricate a reply or parse accept into a real booking)
- `selectInquiry(id: string): void`
- `cancelBooking(id: string): ActionResult`
- `updateEstimate(id: string, patch: Partial<Pick<Estimate, 'status' | 'warehouseArrivalAt' | 'confirmByAt' | 'collectionMinor' | 'handlingMinor' | 'otherMinor'>>): ActionResult`
- `updateContainer(id: string, patch: Partial<Pick<Container, 'cutoffAt' | 'departureAt' | 'arrivalAt'>>): ActionResult`
- `advanceTime(minutes: number): ActionResult`
- `resetDemo(scenarioId: ScenarioId): void` (confirmation happens in Events before calling)
- `ActionResult = { ok: boolean; message: string }`

Helpers exported from `domain.ts`:
- `capacityFor(state: PreviewState, containerId: string): { booked: number; reserved: number; available: number; total: number }`
- `formatTime(iso: string): string` (unambiguous UTC date/time)
- `formatMoney(minor: number): string`
- `scenarioOptions: { id: ScenarioId; label: string; description: string }[]`
- `DEFAULT_HOLD_MINUTES = 5`

Dates stored as ISO UTC. Event datetime-local controls explicitly mean UTC and convert consistently. Money is integer cents, show USD. Shared capacity excludes inactive/expired offers and cancelled bookings. Clock advancement expires outstanding offers exactly at the deadline and never releases accepted bookings. Events create honest local activity entries, not synthetic agent re-evaluation. Persist local preview state across reload using a versioned localStorage key if straightforward; never claim server persistence or multi-browser shared authority. Navigation may use simple hash routes; normal back/forward should work. Expose no debug globals.

## Seed states

- **Competing enquiries**: C1 capacity 30; base confirmed booking 24; A requesting 4 m³ waiting, B requesting 5 m³ with a synthetic active offer at 09:06 expiring 09:11 UTC on 12 October 2026. Booked24/reserved5/free1. Clearly label historical sample conversations and decisions. Seed B offer $750, show service/departure/delivery terms; no user message auto-creates this offer.
- **Capacity recovery**: C1 capacity30; bookings25+3; A waitlisted for4. Cancel 3 m³ booking to reach booked25/free5. Do not automatically generate a new A offer; display that agent re-evaluation is not connected. This accurately previews the event/capacity UI, not a implemented case4 agent.
- **Booking confirmed**: C1 capacity30; bookings25+4; A accepted sample offer for4/$500, no active hold; free1. Advancing past that offer's old expiry leaves booked29/free1. This provides the booked appearance without fake natural-language acceptance.
- **Collection delay**: C1 and C2; A open for4; one estimate for each. Changing C1 warehouse arrival past cutoff records the changed evidence; it does not make an agent decision or silently switch A to C2. Include a clearly labelled sample decision in initial data only if coherent with that initial state.

For all dates use C1 cutoff 12 Oct16:00, departure13 Oct06:00, delivery18 Oct12:00. C2 can depart14 Oct06:00 and deliver19 Oct12:00, cutoff13 Oct16:00. A latest-delivery demonstration is20 Oct18:00. Sample active offers include actual required customer-visible terms in their message text; no private competing/customer costs in chats.

## Verification and delivery

After all agents finish, parent runs one production build/typecheck and launches the real UI. Browser smoke: desktop pages and 390px screenshots; new chats and drafts; locally send two requests; enquiry row selection/Open chat; cancel recovery booking and observe capacity5; advance competition clock5min and observe reservation released; reset booked scenario and advance past old expiry without releasing booking; update estimates/schedules; reset cancel/confirm; observe console errors. No permanent tests needed for this UI-only phase unless uncertainty warrants them. Screenshot files under .impeccable/review. Agent integration fixes remain delegated.

Deliver this plan, a running local URL, screenshot evidence, exercised interactions, and explicit remaining absence of agent/API integration. This is the finished requested UI preview, not a claim that the full freight-forwarding system exists.

## Delivered UI and observed verification

- Implementation: ShellState, ChatSurface, DashboardSurface, and EventSurface subagents. Parent changed planning documents and performed verification, not application implementation.
- `npm run build` passed after integration corrections (TypeScript build and Vite production bundle).
- Browser exercised independent new chats, cross-chat draft preservation and local sends, enquiry selection/Open chat, reset cancellation and confirmation, booking cancellation releasing capacity, five-minute expiry, accepted booking persistence after former expiry, provider cost/timing updates, schedule updates, and negative-cost rejection.
- Cancellation recovery showed 5 m³ free and a current explanation that A can now fit but agent reassessment is disconnected. Expiry released the 5 m³ hold; confirmed bookings remained committed.
- Desktop 1440px and narrow 390px surfaces were inspected; no document-level horizontal overflow observed. A fresh post-build browser session navigated all pages with no reported errors.
- Captures: `.impeccable/review/desktop.png`, `desktop-chats.png`, `desktop-events.png`, `mobile.png`, `mobile-chats.png`, `mobile-events.png`.
- Local URL during delivery: http://127.0.0.1:5467/ . Restart command is documented in README.
- Limits: synthetic histories, browser-local state, no backend or AI. Sending text does not extract requirements, issue offers, or accept a booking. Sample offered/booked states demonstrate those UI components without pretending the real workflow is implemented.
- Independent UI review identified a stale collection-confirmation summary. DashboardSurface corrected it; browser verification showed C1 and C2 confirmed after the provider update. The reviewer scored that finding resolved and returned `ship` for the UI-only preview. Additional captures: `collection-confirmed-desktop.png` and `collection-confirmed-mobile.png`.
