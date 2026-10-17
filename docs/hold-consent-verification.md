# Customer-confirmed hold verification

Verified against the local working tree based on `963ca67b544333d61a31d2a3fc16d11028305940`.

## Behavior

Shipment details alone permit assessment and quotation, not reservation. The quote workflow writes a separate visible customer message asking whether to hold space for five simulated minutes. The question is not hidden inside the structured quote's collapsed original-message disclosure. An explicit original hold request avoids a redundant question.

Every new reservation requires `hold_message_id` citing this customer's processed hold request, fresh renewal request, or acceptance of the exact current quote. Existing restriction, source, quote, price, deadline, capacity, receipt and reset checks remain. Hold consent does not itself accept a booking. The obsolete `renewal_message_id` interface and callers were removed; no schema migration or new business entity was added.

## Checks

- **124 PostgreSQL/native/domain tests passed.** They cover missing/details-only/status/foreign/unprocessed/wrong-quote consent, explicit prequote requests, contextual hold agreement, exact booking acceptance, renewal boundaries, quote replay, native corrections and existing safety/recovery rules.
- The first test run exposed a reset-test helper passing a null message ID after reset. It now retains the actual pre-reset source ID and reaches the stale-run guard. The required native string schema was not weakened.
- Independent read-only source review found no material patch-introduced defect. It did not rerun the model or tests.

## Real UI flow

An isolated database, `freight_hold_consent`, served the actual frontend at port 5468 and API at 8002 with a real agent worker. Run `42313e88-4297-4fde-ae20-6d0f55c5d633`.

1. Customer sent only 4 m³ shipment facts for Singapore to Rotterdam, pickup Z1, readiness 12 October 2026 09:00 UTC, warehouse delivery by 20 October 18:00 UTC. No hold was requested.
2. The agent issued a $500 quote and a separate visible question asking whether to hold the space. **No reservation existed.** Quote ID `47ea76bd-9ca0-48d4-8e07-7385f434dd10`.
3. Customer replied, "Yes, please hold it for me for five minutes. I am not booking yet." Reservation `966b88fb-552e-476f-8b19-92c825db1b81` was created for 4 m³ until 09:05. **No booking existed.**
4. Customer separately accepted the $500 quote and asked to confirm booking. Booking `d217aa07-6013-4637-a5bc-2e627dfad926` then became confirmed.

All customer actions used the real browser UI. State checks were read-only. No policy/reservation injection, fake reply or operator timing gate was used. Renewal source boundaries were covered by native/domain regressions, not claimed as a new live expiry replay in this pass.

## Local rollout

The primary backend API and worker were reloaded. The separately running dashboard UI was left intact. A failed combined-stack start exposed existing listeners; only the verified primary backend processes and the orphan dispatcher from that start were replaced. Final API/worker health was confirmed with the same run `0fa58cfe-6289-40e3-9aef-648324441d4c` and active reservation `5fb9782c-d23f-4fcb-ac61-4ae36689e88c`. No database reset, migration or existing commitment change was performed.

