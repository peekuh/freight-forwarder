# Historical browser verification of the demo runbooks

These historical traces also predate customer-confirmed holds. Automatic reservations below do not establish consent or a pass for the current quote, ask, customer consent, optional hold flow. No outcomes or run IDs have been rewritten.

## Superseded staging and limits

This record predates the genuine-competition correction. Its competition, collection-delay, cost-revision, and first-A confirmation sequences used the now-rejected first-enquiry provider staging. Keep the observed outcomes as historical evidence only. They do not prove genuine equal-evidence competition, current notice/model freshness, or any newly changed runbook. Normal manual timing can now produce an earlier protected A hold or an already-issued quote. No renewed all-seven pass is claimed here.

These browser runs also predate removal of the approval latch. They do not demonstrate the restriction-only contract, no-policy acquisition or approval-free fresh renewal. Preserve their run IDs and observed outcomes. New proof belongs in the parent's separate execution report.

## What was exercised historically

All seven earlier scenarios were exercised against the then-current working tree based on HEAD `79e11abb3b36f9e2e2115d2638d1d033d35395ff`. The browser used the real frontend on port 5468, proxied to a real API on port 8002 and an agent worker against the separate PostgreSQL database `freight_ui_runbooks_79e11abb`. The operator's existing app and database were not reset.

Customer messages, new chats, resets, provider changes, cancellations, and clock advancement used the actual UI. Read-only snapshots checked the resulting records. No API write commands, forced reservations, policy injections, or fabricated assistant replies were used. Model status reported `gpt-5.4`.

The runbook messages are suggested language, not verbatim transcripts of these runs. The checks followed the same sequence of ordinary openings, clarification, external events, and natural acceptance. The observed outcomes below are verification evidence, not guarantees of identical replies on every future run.

## Observed terminal outcomes

Capacity figures are booked, reserved, and available m³ on C1 unless a different container is named.

| Scenario | Observed result | Final capacity | Verification run |
|---|---|---|---|
| 1 | A and B clarified their own requirements. B held 5 m³, then booked through natural acceptance. A did not hold or book the same space. | 29 / 0 / 1 | `34626d6b-5d1b-453a-992b-61077f92789a` |
| 2 | B's actual hold expired after a six-minute manual advance. A obtained a separate hold without another A message and booked after acceptance. B stayed expired. | 28 / 0 / 2 | `69ed13b2-35a8-4ef8-a50d-28d8062e78fc` |
| 3 | A's 09:02 answer deadline was recorded and appeared in updated Current facts and the actual response. At 09:02, B retained the same hold, volume, and original 09:05 expiry. A had no hold or booking. | 24 / 5 / 1 | `4b41ec6c-aec9-492d-9803-876e12b970d3` |
| 4 | Cancelling the historical 3 m³ booking caused a proactive A hold without a new A message. A booked, and its confirmed space remained booked after the former hold deadline. | 29 / 0 / 1 | `27f67394-f7c8-491f-9675-9047d2d8b0e5` |
| 5 | A's confirmed C1 collection arrival at 18:00 missed the 16:00 cutoff. The agent used C2's own evidence, held there, and booked after natural acceptance. | C1 25 / 0 / 5; C2 4 / 0 / 26 | `8adb21d3-1954-4955-a250-eab38d9833af` |
| 6 | The agent honored the request to wait for firm collection costs. No quote or hold existed before the update. Collection increased to $600, total costs to $700, and the only issued offer booked at $800 under the current $100 contribution floor. | 28 / 0 / 2 | `a7188364-b250-48fa-bea1-02be452bd842` |
| 7 | A's real 4 m³ hold expired before B started. B booked 3 m³. A's casual late acceptance received an actual no-booking answer because only 3 m³ remained. B's booking stayed unchanged. | 27 / 0 / 3 | `14bdd9c7-9fd1-42f7-8c3a-e9559f7de7d5` |

## UX decisions

The requested opening flow already works. A seeded conversation shows an existing confirmed booking. New chat creates another independent conversation. Missing facts produce normal clarification, and the operator can start B while A remains unresolved. Events change outside evidence. Dashboard shows actual commitment changes and current enquiry facts.

No application code, styling, schema, or infrastructure changes were needed. The deliverable replaces the older combined runbook with seven individual how-to guides. It removes ID-based acceptance as a requirement, adds cases 6 and 7, uses visible checkpoints instead of fixed sleeps, and makes the current fixture numbers explicit. The task did not add draft-preservation work or other small-polish requirements.

A response deadline already appears in the enquiry's updated summary and activity. No new deadline editor was added. An estimate can appear before the agent has finished collecting shipment facts, so the guides require known shipment volume, arrival, and costs before an operator update.

## Verification corrections and limits

- An initial automation check read the old chat immediately after selecting a new one. Waiting for the rendered chat heading removed that observation race. No draft-loss product defect was established.
- Browser automation initially entered the native datetime field incorrectly. The app rejected the invalid date. The passing collection-delay check used the actual form with the corrected valid UTC value and observed the provider change before crediting the result. The invalid submission was not counted as a passing event.
- Record receipt and UI rendering are asynchronous. The checks waited for the corresponding visible ledger when capturing the final capacity view, rather than treating a successful submission as a booking.
- The provider and freight ledger are simulated. Model decisions and messages are real model outputs. This is one exercised pass per scenario, not a reliability estimate or proof for arbitrary wording.

The decision trail for this work is `/tmp/freight-ui-runbook-decisions.tsv`. It records the scope, scenario outcomes, and verification corrections. No commit, push, merge, or pull request was made for this task.
