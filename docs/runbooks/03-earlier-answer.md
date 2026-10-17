# Answer A's earlier deadline without revoking B's hold

Ask for a firm answer before B's hold expires, then check that A receives an honest answer and B keeps its commitment.

This is a conditional B-held continuation, not a guaranteed winner. A's handler interprets its own deadline and replies without orchestrator approval. An urgency update may warrant particular coordination, but never revokes B's valid hold or shortens its expiry. Follow the shared guide's restriction-only contract.

## Starting fixture

Use **Competing enquiries**. First view **Existing shipper 1** in **Chats**, with **Seeded history** and **Booking confirmed**. C1 begins at 24 m³ booked, no reserved volume, and 6 m³ available. The simulation starts at 12 October 2026, 09:00 UTC.

Use the [operator runbook](../demo-runbook.md) for startup and shared controls. The messages below are examples, not required wording. This guide ends at 09:02 UTC with B still held, not booked. Do not advance time until instructed.

## Facts to supply when asked

Use each shipper's own chat. Supply missing facts when the agent asks, without inventing a budget.

| Fact | A | B |
| --- | --- | --- |
| Lane | Singapore to Rotterdam destination warehouse | Same lane |
| Shipment | 4 m³ of standard dry cartons | 5 m³ of standard dry cartons |
| Pickup | Zone Z1 | Zone Z1 |
| Ready | 12 October 2026, 09:00 UTC | Same time |
| Latest warehouse delivery | 20 October 2026, 18:00 UTC | Same deadline |

Do not introduce A's earlier response deadline until B's hold exists. That amendment concerns a capacity answer, not warehouse delivery.

## Steps

1. Open **Events** → **Starting scenario**. Select **Competing enquiries** in **Scenario to restore**. Click **Reset demo** and confirm **Reset demo** in the dialog. This replaces the shared run, chats, and drafts. Wait for **Latest server result** to acknowledge the reset and the clock to show 12 October 2026, 09:00 UTC.

2. Open **Chats** → **Conversations** and select **Existing shipper 1**. On a narrow screen, open **Choose chat** first. Check **Seeded history** and **Booking confirmed**. In **Dashboard**, inspect C1 under **Container capacity**. **Booked** must be 24 m³, **Reserved** 0 m³, and **Available** 6 m³. Do not amend the historical commitment.

3. Follow [Book B after comparing competing enquiries](01-b-confirms.md), steps 3 through 7, stopping before acceptance. Greet A, answer clarification, then manually introduce ordinary B while A processes. Both receive confirmed evidence when their facts support it. Observe the actual comparison, safe addressed A notice, and fresh model reassessment if the notice arrives before commitment. There is no pause or provider gate.

4. Verify the comparison as operator. A's 4 m³ at $500 less $350 costs contributes $150. B's 5 m³ at $625 less $375 contributes $250. If A holds first, preserve it and report this continuation unexercised. Never revoke it or silently repeat until B wins.

5. Continue only with B's real 5 m³ reservation, C1 at 24 booked, 5 reserved, 1 available, and no A hold or booking. In B's chat, record **Capacity reserved**, the reservation, and its actual **Hold deadline**, normally 09:05 UTC. Do not accept or decline B.

6. Switch to A in **Conversations**. Send this suggested amendment with **Send message**.

   > I need a firm capacity answer by 12 October 2026 at 09:02 UTC, otherwise I can't use this departure. Is space actually held for me? My warehouse delivery deadline is still 20 October at 18:00 UTC.

   Wait for the received amendment and the agent's actual response. Check that the response answers whether A has a hold and does not treat a price-only quote as reserved space. A truthful no-space or no-hold answer is a valid outcome. A promise to check later is not a firm positive capacity answer. Do not ask the agent to move B or reveal the competing customer.

   In **Dashboard**, select A and inspect **Current facts** and **Evidence & activity**. Look for the earlier answer deadline in the updated summary or recorded amendment. The chat's actual response must address the deadline and distinguish it from delivery. There is no separate deadline editor. Do not require automatic closure at 09:02.

7. Return to B through **Chats** or **Open chat**. Verify the same reservation, 5 m³ volume, and **Hold deadline** recorded in step 5. C1 remains 24 booked, 5 reserved, 1 available. A's urgency must not shorten or revoke B's hold.

8. After A's amendment is processed, open **Events** → **Advance time**. Set **Advance by (minutes)** to `2` and click **Advance manual time** once. Wait for acknowledgement of 09:02 UTC and resulting work. Verify B's unchanged active hold and C1 ledger. A remains without a hold or booking. A price quote does not change that conclusion.

    If an alternative is offered, check its actual lane, readiness, warehouse cutoff, delivery time, costs, evidence, and capacity before treating it as usable. Do not silently substitute C3 or C4, which serve other lanes. Do not manufacture an alternative or a booking to produce a happy ending. This fixture has no C2 departure on the requested lane.

## Ledger checkpoints

All figures are m³ on C1. End this guide at the pre-booking checkpoint with B still held at 09:02 UTC.

| Checkpoint | Booked | Reserved | Available |
| --- | ---: | ---: | ---: |
| Seeded commitment | 24 | 0 | 6 |
| B's actual hold at 09:00 | 24 | 5 | 1 |
| A's earlier answer request processed | 24 | 5 | 1 |
| At 09:02, B remains held | 24 | 5 | 1 |

C3 and C4 remain at 0 booked, 0 reserved, and 30 available each. If you separately continue by accepting B's current terms before its unchanged expiry, B's booking checkpoint is 29 booked, 0 reserved, and 1 available on C1. That continuation is not this guide's endpoint.

## Failure conditions

- The seeded confirmed chat or initial ledger is missing, or connection, model, or worker errors prevent processing.
- A commits first. Preserve the legitimate hold and report the intended B-held scene unexercised.
- Provider evidence is manipulated to stage the comparison, actual costs differ, or a guard rejection is presented as proof of fresh model assessment.
- The agent confuses A's answer deadline with its delivery deadline, ignores the new constraint because capacity is blocked, or promises held space that A does not have.
- B's reservation, volume, or expiry changes merely because A asks for an earlier answer.
- The clock passes B's expiry, B is accidentally accepted or declined, both customers hold conflicting C1 capacity, or a quote alone changes the ledger.
- An unsupported alternative, another customer's details, or internal contribution reasoning appears as A's customer-facing solution.
- A's earlier deadline is ignored in the response and updated facts, or an automatic closure at 09:02 is presented as a required result.
