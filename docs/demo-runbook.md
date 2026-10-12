# Operator runbook

Open http://127.0.0.1:5467/ after `make dev`. The API and agent worker must both be running. The model may take several seconds; use the Dashboard's actual progress, not a fixed pause. Business time advances only through Events.

A and B below mean the first and second new chats you create, not fixed shipper labels. Historical seeded shippers remain visible. Use the actual reservation ID shown in your chat when accepting, not an example ID from a planning document.

## Requests to paste

A:

> Please quote and reserve 4 m3 of standard dry cartons from Singapore to Rotterdam, pickup zone Z1. Cargo is ready 12 October 2026 at 09:00 UTC and must arrive by 20 October 2026 at 18:00 UTC. If there is no space, keep me on the waiting list. I will separately accept the reservation before booking.

For B, use the same request with **5 m3** instead of 4 m3.

A price quote alone does not reserve space. Wait for a separate reservation confirmation and its deadline. Reply `Accept <actual reservation ID>` to turn that hold into a booking. No extra quote acceptance is required merely to receive a temporary hold.

Those endpoints are example fixture data, not application defaults. The same enquiry flow works with other stored lanes. For example, replace the endpoints with Mumbai→Dubai or Shanghai→Hamburg to use the unrelated seeded departures. The agent cannot offer an unavailable pair; alternatives require customer agreement, not silent rerouting.

## Cases 1–3: competing enquiries

1. On Events, select **Competing enquiries** and confirm **Reset demo**. The clock starts at 09:00 UTC, with 24 m³ booked and 6 m³ free.
2. Create A's chat and paste the 4 m³ request. Its first collection estimate is deliberately provisional; A cannot reserve against unconfirmed provider evidence.
3. Create B's chat and paste the 5 m³ request. Do not wait for A to finish before sending B.
4. On Events → **Fulfilment estimate**, select A's C1 estimate and change its status to **Confirmed**. Preserve the supplied times and costs. This is a provider update, not a command choosing a winner.
5. Observe the real comparison and B's separate five-minute reservation. A may still receive a non-reserving quote.

### Case 1: B confirms

Accept the reservation in B's chat before its displayed expiry. B becomes booked; A does not get the same capacity.

### Case 2: B does not confirm

Do not accept B's hold. Advance the manual clock by five minutes. B's hold expires; the agent reconsiders A. Wait for A's actual reservation and then accept it. Expiry alone never books A.

### Case 3: A asks for an earlier answer

While B's hold is active, send A:

> I need a firm capacity answer by 12 October 2026 at 09:02 UTC, otherwise I cannot use this departure. Is space actually held for me?

Observe the recorded deadline and the reply. B's existing expiry must not shorten. Advancing two minutes must not give A B's held space. The system can give an honest negative answer; it must not double-promise capacity to make the demonstration look successful.

## Case 4: capacity recovery

1. Reset to **Capacity recovery**. C1 has historical bookings of 25 and 3 m³, leaving 2 m³ free.
2. Create A and paste the 4 m³ request. Observe the quote/waiting state with no hold.
3. On Events → **Cancel booking**, choose the historical **3 m³** booking, not the 25 m³ booking, and confirm cancellation.
4. Without sending another A request, observe the re-evaluation and separate 4 m³ reservation. The ledger becomes 25 booked, 4 reserved, 1 available.
5. Accept A's actual reservation in chat. The ledger becomes 29 booked, 0 reserved, 1 available.
6. Advance six minutes. The completed booking remains; its former hold expiry cannot free the space again.

## Case 5: collection delay

1. Reset to **Collection delay**. Both C1 and C2 are available to investigate.
2. Paste A's request and append: “Prefer the earliest C1 departure if collection is feasible; C2 is acceptable if C1 cannot meet its cutoff.”
3. Once A's C1 estimate appears, use Events → **Fulfilment estimate** to set its status to **Confirmed** and its warehouse arrival to **12 October 2026, 18:00 UTC**. C1's cutoff is 16:00, so that collection plan cannot use C1.
4. Observe the agent evaluate C2 using C2's own timing and costs. It may quote C2 without a hold; only the subsequent reservation commits temporary capacity.
5. Accept the actual C2 reservation. The booking must be on C2 and meet the original customer delivery deadline.

## Useful checks during the demo

- Switch chats while agents work; unsent drafts remain independent.
- Missing readiness or delivery information should produce a clarification, not invented facts.
- Missing origin/destination should produce a neutral clarification, not select a lane. A greeting supplies no shipment requirements.
- Asking for an unavailable pair preserves that request and returns a truthful no-matching-departure explanation; the finite current inventory can be described without pretending it serves the requested lane.
- Watch **Booked / Reserved / Available**, not merely whether a quote appeared.
- Reset is global and discards the current run. It restores starting facts, not a replay of customer or agent messages.
- External controls change evidence. They never directly select a winner or type a replacement available-capacity total.
