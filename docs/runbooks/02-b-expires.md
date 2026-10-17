# Book A after B's hold expires

Let B's real reservation expire, then accept A's separate fallback hold without renewing B.

## Starting fixture

Use **Competing enquiries**. Begin with **Existing shipper 1** visible in **Chats**, marked **Seeded history** and **Booking confirmed**. At 12 October 2026, 09:00 UTC, C1 has 24 m³ booked, 0 reserved, and 6 available.

Use the [operator runbook](../demo-runbook.md) for startup and shared controls. The messages below are examples, not required wording. Do not advance time until B has an actual hold. The manual clock does not move while agents process messages.

## Facts to supply when asked

Keep each shipper's facts in its own chat. Opening messages can omit details. Answer actual clarifications from this table.

| Fact | A | B |
| --- | --- | --- |
| Lane | Singapore to Rotterdam destination warehouse | Same lane |
| Shipment | 4 m³ of standard dry cartons | 5 m³ of standard dry cartons |
| Pickup | Zone Z1 | Zone Z1 |
| Ready | 12 October 2026, 09:00 UTC | Same time |
| Latest warehouse delivery | 20 October 2026, 18:00 UTC | Same deadline |

Do not add an earlier answer deadline or a budget in this case.

## Steps

1. Open **Events** → **Starting scenario**. Choose **Competing enquiries** in **Scenario to restore**. Click **Reset demo** and confirm with **Reset demo**. The reset replaces the shared run, including all chats and drafts. Wait for **Latest server result** to acknowledge the reset and for the clock to show 12 October 2026, 09:00 UTC.

2. Open **Chats** and select **Existing shipper 1** from **Conversations**. On mobile, use **Choose chat** to open the list. Check its **Seeded history** and **Booking confirmed** state. In **Dashboard** → **Container capacity**, verify C1's **Booked** 24 m³, **Reserved** 0 m³, and **Available** 6 m³. Leave the historical commitment unchanged.

3. Follow [Book B after comparing competing enquiries](01-b-confirms.md), steps 3 through 7, stopping before acceptance. Greet A, answer its clarification, and manually introduce ordinary B while A processes. Both have confirmed evidence when facts support it. There is no pause, provider gate, or guaranteed winner. Observe the actual addressed notice and fresh model reassessment if they reach A before commitment.

4. Check the actual comparison. A's 4 m³ at $500 less $350 costs contributes $150. B's 5 m³ at $625 less $375 costs contributes $250. Both fit individually in 6 m³, but not together. If A holds first, preserve it and report this B-expiry continuation unexercised.

5. Continue only after B has a real 5 m³ hold and C1 reads 24 booked, 5 reserved, 1 available. A has no hold or booking and has waiting-list consent. In B's chat, record **Capacity reserved** and the actual **Hold deadline**, normally 09:05 UTC. Send no acceptance or further B message. Resolve earlier receipts before advancing so timely unresolved input does not legitimately protect the hold.

6. Open **Events** → **Advance time**. Set **Advance by (minutes)** to `6`. Click **Advance manual time** once. Wait for **Latest server result** to acknowledge 09:06 UTC and B's actual **Reservation expired** state, with no booking. An unexpired price quote is not a continuing hold.

7. Follow A's reassessment without another A prompt. B's expiry releases 5 m³, briefly restoring 24 booked, 0 reserved, 6 available. If an actual restriction on A remains, the orchestrator must explicitly clear its obsolete grounds and notify A. A then independently revalidates and may create its separate 4 m³ hold without a positive grant. Clearing itself creates no hold. Check the real quote and deadline, normally 09:11. Do not advance again. B stays expired without fresh interest; expiry alone cannot create a new veto.

8. In A's chat, review its current quote and active hold. Send this suggested acceptance with **Send message**.

    > Yes, please book my 4 m³ shipment on the terms you've quoted.

    Wait for **Booking confirmed** and an actual confirmed booking record. In **Dashboard**, verify C1 is 28 booked, 0 reserved, and 2 available. B remains unbooked. Expiry enabled reconsideration; it did not itself book A.

## Ledger checkpoints

All figures are m³ on C1. The guide ends with A booked after B's expiry.

| Checkpoint | Booked | Reserved | Available |
| --- | ---: | ---: | ---: |
| Seeded commitment | 24 | 0 | 6 |
| B's hold | 24 | 5 | 1 |
| B expires, before A reserves | 24 | 0 | 6 |
| A's separate hold | 24 | 4 | 2 |
| A's confirmed booking | 28 | 0 | 2 |

C3 and C4 remain at 0 booked, 0 reserved, and 30 available each. Neither serves Singapore to Rotterdam.

## Timing outcomes and failure conditions

- The starting seeded chat or ledger is missing, or model, connection, or worker errors prevent actual processing.
- A holds first. Preserve the run and report the B-expiry continuation unexercised. Do not preempt A or silently rerun until B wins.
- Time advances before B actually holds space, provider status was manipulated to stage competition, or a stale reserve result is passed off as actual model reassessment.
- B is accepted, renewed automatically without fresh post-expiry customer interest, or remains held after all timely receipts are resolved and expiry is processed.
- A receives only a quote or clearing notice, not a real 4 m³ reservation. Neither is a hold.
- A is booked without customer acceptance, either shipment consumes capacity twice, or both shipments hold overlapping C1 capacity.
- A requires a new prompt despite its still-applicable explicit hold request from guide 1 and supported opportunity. Waiting-list consent alone does not authorize reservation. Inspect actual waiting reason and activity; do not silently prompt through a failed consent-backed transition.
- A customer chat exposes another shipper's information or private contribution comparison.
