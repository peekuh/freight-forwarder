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

3. In **Chats**, click **New chat**. Remember the actual shipper label as A. In **Message as [that shipper]**, enter this suggested opening and click **Send message**.

   > Hi, I need to send 4 m³ of cartons from Singapore to Rotterdam. Can you help?

   Wait for receipt and any clarification. Supply the missing facts from the table. Include this suggested request when discussing space.

   > Please check collection and hold space briefly while I decide. If space isn't available, keep me on the waiting list.

   In **Dashboard**, select A in **Enquiries** and watch **Evidence & activity**. Wait until A's row shows 4 m³ and its C1 warehouse-arrival evidence is known. Leave that estimate provisional, then start B while A is unresolved. A may receive a non-reserving price quote; do not accept it as a booking.

4. Click **New chat** in **Chats** while A is still unresolved. Remember its actual label as B. Send this suggested opening.

   > Can you check space for 5 m³ of cartons from Singapore to Rotterdam?

   Answer B's clarifications using the table. Ask for a brief hold while deciding, but do not accept a booking. In **Dashboard**, wait for B's C1 evidence and **Candidate proposal updated** activity. B must have concrete requirements and a current proposal before the next step. Do not wait a fixed number of seconds.

5. In **Events** → **Fulfilment estimate**, inspect the actual C1 rows for A and B, not the historical shipper. Default costs are A $250 collection, $100 handling, and $0 other, and B $250 collection, $125 handling, and $0 other. At the current $125 per m³ reference rate, A's $500 price contributes $150 after $350 costs. B's $625 price contributes $250 after $375 costs. Check costs as well as price. If those facts differ, stop rather than assume B is commercially preferred.

6. Select A's actual C1 row in **Fulfilment estimate**. Set **Estimate status** to **Confirmed**. Preserve **Warehouse arrival (UTC)** at 12 October 2026, 14:00 UTC, **Confirm by (UTC)** at 12 October 2026, 11:30 UTC, **Collection (USD)** 250, **Handling (USD)** 100, and **Other costs (USD)** 0. Click **Apply estimate update**. Wait for **Latest server result** to show **Server acknowledged**, then observe agent reassessment. This changes evidence, not the chosen customer. Do not release B if B already has a valid hold.

7. In **Dashboard**, wait for B's actual 5 m³ C1 hold and C1 totals of 24 booked, 5 reserved, and 1 available. Select B in **Enquiries** and click **Open chat**. Check **Capacity reserved** and the actual **Hold deadline**, normally 09:05 UTC with the clock still at 09:00. A must have no hold or booking. Do not send B an acceptance or any further shipper message. Before advancing, let any earlier B messages finish interpretation so an unresolved pre-expiry receipt does not legitimately protect the hold.

8. Open **Events** → **Advance time**. Set **Advance by (minutes)** to `6`. Click **Advance manual time** once. Wait for **Latest server result** to acknowledge the clock change to 09:06 UTC and B's reservation expiry. This crosses the five-minute business-time hold without racing model latency. In B's chat, expect the actual reservation to show **Reservation expired**, with no confirmed booking. An unexpired price quote is not a continuing hold.

9. In **Dashboard**, follow A's reassessment without sending another A prompt. B's expiry releases 5 m³, briefly restoring C1 to 24 booked, 0 reserved, and 6 available. This intermediate ledger may pass before you view it. Wait for A's separate 4 m³ hold, supported by current evidence and quote terms. C1 then reads 24 booked, 4 reserved, and 2 available. Select A in **Enquiries** and click **Open chat** to inspect its actual quote and **Hold deadline**, normally 09:11 UTC. Do not advance the clock again. B must remain expired, not automatically renewed.

10. In A's chat, review the current 4 m³ quote and active hold. Send this suggested acceptance with **Send message**.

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

## Failure conditions

- The starting seeded chat or ledger is missing, or model, connection, or worker errors prevent actual processing.
- A gets a valid hold before B can compete. Stop and reset; do not preempt A to force the sequence.
- Time advances before B actually holds space, or B's concrete proposal is absent when A's evidence is confirmed.
- B is accepted, renewed automatically without fresh post-expiry customer interest, or remains held after all timely receipts are resolved and expiry is processed.
- A receives only a quote or policy permission, not a real 4 m³ reservation. Do not accept these as a hold.
- A is booked without customer acceptance, either shipment consumes capacity twice, or both shipments hold overlapping C1 capacity.
- A requires a new prompt to obtain the fallback despite its active waiting-list consent and supported opportunity. Inspect the actual waiting reason and activity; do not silently prompt through a failed proactive transition.
- A customer chat exposes another shipper's information or private contribution comparison.
