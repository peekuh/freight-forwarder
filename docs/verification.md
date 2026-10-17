# Historical exercised verification

These historical checks also predate customer-confirmed holds. Automatic reservations below are not new passes for the quote, ask, customer consent, optional hold flow or its required hold_message_id evidence. Preserve their original observations; parent records new verification separately.

This records earlier executed checks, not proof of the corrected genuine-competition contract. Earlier fixture-dependent scenarios used first-enquiry provider staging, now rejected system-wide. Their results do not demonstrate equal-evidence competition or the new response-paired notice freshness boundary. See [Fixture integrity](fixture-integrity.md) and the separate [current verification record](genuine-competition-verification.md).

These checks also predate the restriction-only ownership correction. They are not proof of independent no-policy acquisition, local post-expiry renewal or sparse restriction/clear behavior. Parent must record new evidence separately; the historical results below remain unchanged.

The earlier system used Django/Ninja, PostgreSQL, native LangGraph graphs/tool execution/checkpoints, and real OpenAI Responses API calls. Freight/provider data was seeded. Keep the observations below in their historical context.

## Build, setup, and deterministic checks

- The pre-implementation wireframe and planning baseline was committed as `12e97cd` before application code was added.
- `make setup` succeeded: dependency installation, Django migrations, and `seed_demo --if-empty`. The existing world was preserved on a subsequent setup run.
- `make dev` was exercised as the actual startup path for the API, LangGraph worker, and Vite frontend.
- Final `make test`: **53 tests passed** on PostgreSQL. This includes capacity/policy constraints, concurrent reservations, command idempotency, pending-input and stale-revision barriers, quote/reservation separation, expiry and receipt ordering, reset isolation, native checkpoint recovery, notification atomicity, privacy boundaries, and distinct generated chat names.
- Final `make build`: TypeScript and Vite production build passed.
- `makemigrations --check --dry-run`: no changes detected.
- `/api/openapi.json` returned the declared API routes. `/api/events/stream` returned `text/event-stream` and an initial `state` notification.
- `.env`, `backend/.venv`, and `frontend/node_modules` were confirmed ignored by Git. No credential values were printed or committed.

## Real API and model scenarios

Executed as one sequential run:

```sh
cd backend
uv run python scripts/live_scenarios.py --allow-reset
```

Model: `gpt-5.4`, low reasoning effort, native Responses transport. The script submits customer messages and external facts through HTTP; it does not publish allocation policy, choose a winner, inject an agent reply, or call reservation tools directly.

| Scenario | Observed terminal outcome |
|---|---|
| 1: B confirms | B obtained the five-minute reservation and booked. A did not acquire the same space. Ledger: 29 m³ booked, 0 reserved, 1 available. |
| 2: B does not confirm | B's hold expired without automatic renewal. A separately obtained a hold and then booked after accepting it. Ledger: 28 m³ booked, 0 reserved, 2 available. |
| 3: A requests an earlier answer | A's new response deadline was recorded. B's existing reservation expiry was unchanged, and A did not obtain its capacity before or at A's earlier deadline. |
| 4: Cancellation reopens capacity | An external 3 m³ cancellation caused a proactive hold for A without another A enquiry message. A accepted and booked. Advancing past the hold's old expiry did not release booked space. |
| 5: Collection evidence invalidates C1 | Updating C1's warehouse-arrival estimate beyond cutoff led to a C2 reservation and booking within the customer's original delivery deadline. No C1 hold was created against the conflicting evidence. |

Earlier integration attempts exposed real defects and model mistakes. They were not counted as passes or replaced with a deterministic agent fallback. The corrections are explained in `decisions.md`: fresh context loading, atomic selected notifications, aggregate permission validation, native waiting/recovery, typed constraint updates, role-scoped information, pricing arithmetic, and the distinction between temporary reservation and booking acceptance.

## Browser-driven end-to-end check

Using the actual React application at `http://127.0.0.1:5467/`:

1. Selected Capacity recovery and confirmed Reset through the Events UI. Only the historical seed commitments remained.
2. Created two separate customer chats. Entered drafts in both, switched between them, and verified each draft was preserved.
3. Submitted a complete 4 m³ request and a separate incomplete 2 m³ request while agent processing continued; there was no global send lock.
4. The incomplete enquiry received a real clarification asking for cargo-ready and delivery dates. It received no invented booking.
5. The complete enquiry received a non-reserving quote while only 2 m³ was available.
6. Cancelled the historical 3 m³ booking through Events. Without resubmitting the customer request, the agent created a separate 4 m³ reservation. The live ledger showed 25 booked, 4 reserved, 1 available.
7. Accepted the actual reservation through the chat composer. A real booking was confirmed; the ledger showed 29 booked, 0 reserved, 1 available.
8. Advanced the manual clock by six minutes through Events. The converted hold did not expire back into free capacity, and the incomplete enquiry remained unbooked.

This browser run also exposed and corrected auto-generated chat labels being reused after a prior chat received its first message. Two regression tests now cover that label lifecycle and collision with an explicit name.

## Render and error-state checks

- Desktop: 1440 × 960 viewport.
- Mobile: 390 × 844 viewport, including selecting the confirmed customer's chat.
- Actual screenshots were inspected. Neither viewport had horizontal overflow; final browser runtime-error lists were empty.
- Model errors from earlier development runs were visibly surfaced rather than hidden as successful agent replies.
- The Impeccable detector was run. It reported typography advisories against the retained design ramp and an Inter-font preference warning; the documented/pinned wireframe typography was intentionally retained rather than restyled. A detector context mismatch was reported because its flagged sizes are explicitly listed in `frontend/DESIGN.md`.

## Greeting/tool-schema regression

- The user's actual `hello` message (`2b48528c-91a6-4ed3-9831-66fb4a385b98`) had failed before this fix. The corrected worker resumed the failed native checkpoint without resetting any conversations. The message became processed, the session returned to waiting without error, and it replied asking for shipment details. Volume, readiness, delivery/response deadlines, and budget remained unknown.
- Real greeting smoke: a separate enquiry received a clarification with no quote or hold. A later 2 m³ shipment message in the same conversation produced a real price-only quote, with no reservation.
- The full regression suite now passes **56 tests**, including native invalid-argument recovery, empty patches preserving existing facts, and partial amendments changing only supplied fields. No invalid argument is converted to a fabricated requirement or swallowed as a successful update.


## Data-driven endpoint cutover

- Replaced the enquiry's fixed route reference with origin/destination fields and added endpoints to existing departures; no new route or location entity. Runtime prompts, tool descriptions, quote scope, and matching no longer contain seeded city-name branches or a first-lane fallback.
- The live migration preserved the same run UUID, all 7 existing chats, 20 messages, 3 bookings, and 29 m³ of confirmed freight. It enriched known historical terms and added unrelated departures without resetting the user's world.
- Real current-world checks: a neutral `Hi!` produced no assumed lane; a Mumbai→Dubai request reached a real C3 quote, five-minute hold, and accepted booking; Shanghai→Hamburg produced a C4 price-only quote; Oslo→Lisbon stayed recorded as requested and received a truthful unavailable reply with no quote/hold; unknown endpoints were clarified and a later same-chat endpoint update produced the correct quote.
- Re-ran all five original scenarios plus the unrelated-lanes quote→hold→booking case against a separate verification database/API. **All six passed** without resetting the operator's current world.
- In that isolated database, inserted a Sydney→Auckland departure as ordinary data, without changing code, prompts, or schema. The actual agent found it and produced the correct quote, including interpreting generic warehouse-delivery wording as service scope rather than a different place.
- An earlier alternate-departure run exposed an evidence-bookkeeping stall. `prepare_options` now refreshes every matching assessment, including disqualified departures, before the allocator chooses; the rejected C1 evidence no longer leaves a C2 decision waiting indefinitely.
- Final `make test`: **67 passed**. Final frontend TypeScript/Vite build passed. Migration consistency check reported no changes. New coverage includes missing/unsupported/directional endpoints, independent lanes, migration preservation, sparse endpoint follow-ups, and complete refresh of rejected alternatives.
- Browser-checked current desktop/mobile lane labels and quote details: distinct stored endpoints are visible, no horizontal overflow or runtime errors. Historical messages are preserved rather than rewritten.

## Assessment-refresh and expired-hold regression

- `uv run python manage.py test freight orchestration --noinput`: **71 passed**. New native-tool coverage checks that a provider-confirmation task reaches its selected handler without private comparative rationale, the handler can refresh its own assessment while reservation is forbidden, and malformed policy arguments cannot publish policy/notices before a corrected call succeeds.
- Real API/model runs used a separate `freight_notice_verification` database on port 8002. The current operator run and chats were not reset. Customer messages and provider updates went through HTTP; no policy, reservation, or booking was injected through domain services.
- The fixture starts with 24 m³ booked and 6 m³ available, rather than the original illustrative 5 m³. A's 4 m³ quote used provisional estimate revision 1; a status-only provider confirmation led to a refreshed assessment and a real five-minute hold without another customer prompt.

| Late-acceptance branch | Observed terminal outcome |
|---|---|
| B books after A's expiry | A's hold expired. B accepted naturally and booked 3 m³. A's later natural acceptance received an explicit explanation that 3 m³ remained against its 4 m³ requirement. No A hold/booking, no resurrection, B's booking unchanged. Ledger: 27 booked / 0 reserved / 3 available. |
| Enough capacity remains | After A's original hold expired, its natural late acceptance led to revalidation, a different reservation, and a booking. The original hold remained expired. Ledger: 28 booked / 0 reserved / 2 available. |

An earlier rehearsal exposed repeated unsupported policy-decision fields and a recursion-limit error; it was not counted as a pass. The native tool now exposes the existing decision contract as a Pydantic schema. The successful rerun used unchanged allocation/capacity guards. Positive-branch verification run: `6087ca0e-d914-4d1e-a7ed-974ff6e8a36a`.

A separate settled-handler check waited for all preceding work to finish before confirming provider estimate `2d559250-d94a-44ca-bfff-d25ed9a9a0d7`. The native checkpoint shows the addressed instruction to refresh against revision 2, followed by `prepare_options`, progress, and waiting. The proposal advanced from estimate revision 1 to 2, and a real five-minute hold appeared with only the original customer message—no nudge or forced refresh.

- Enquiry session: `b7f40828-ee9d-4e6e-91ca-4337a068850a:inquiry:cce5ad9f-bf2e-495f-a59a-5ec19119e2fa`.
- Orchestrator session: `b7f40828-ee9d-4e6e-91ca-4337a068850a:orchestrator:global`.

## Boundaries

These results demonstrate the named workflows and tested invariants, not universal correctness for arbitrary customer language. Model access is required, calls are billed to the configured account, and model latency can vary. The provider and freight ledger are simulated. This is a localhost single-operator demo without production authentication, payments, customs processing, or real carrier bookings. Jev is not used.
