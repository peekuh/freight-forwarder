# Fixture integrity and genuine competition

## Current contract and evidence status

This contract replaces the first-enquiry provider staging documented at baseline `79e11abb3b36f9e2e2115d2638d1d033d35395ff`. Operation is normally asynchronous with manually timed inputs. There is no reservation pause, forced delay, arm/resume control, new execution-control API, or special cost-pending fixture. The [current verification record](genuine-competition-verification.md) separates tested outcomes, metadata-clean evidence and missed timing windows.

An enquiry can genuinely reserve as soon as its shipment facts, provider evidence, policy, quote, deadlines, and capacity permit. It does not wait for a future competitor or alert. If A commits before B's relevant information arrives, A keeps its real hold. That is an honest result, not a reason to manufacture a different scene.

## Audit findings and disclosed conditions

The source audit found `firstEnquiryProvisional` in seed configuration, `firstInquiryId` capture on message receipt, and a provider-status branch that made the first customer's C1 evidence provisional while later equivalent customers received confirmed evidence. Competition and collection-delay used this branch. The live competition driver and runbooks depended on leaving A provisional, introducing B, then confirming A. Cost-revision reused that first-customer uncertainty. Those mechanisms are rejected system-wide, not moved into another profile.

Legitimate seeded facts remain visible and material:

- Competition starts C1 with a historical 24 m³ booking and 6 m³ free. Recovery starts with historical 25 m³ and 3 m³ bookings. Booking confirmed starts with 25 m³ and 4 m³ bookings. Collection delay starts C1 with 25 m³ booked and empty C2 on the same lane.
- Historical bookings include seeded acceptance, quote, converted reservation, and provenance. They represent existing commitments, not newly observed agent choices.
- C1's cutoff, sailing and arrival dates, C2's different schedule, pickup-zone costs, handling costs, lane data, and the current $100 contribution floor are curated demonstration facts. They constrain actual feasibility and pricing.
- Lane demand profiles are seeded historical estimates, not promised future arrivals or a preselected winner.
- Real customer requirements, missing readiness or volume, unsupported pickup zones, current provider updates, existing holds, and confirmed bookings can legitimately change eligibility.
- The operator visibly injects provider arrival or cost changes, cancels the actual 3 m³ historical booking, or advances the manual business clock. These are disclosed events. They are not autonomous provider integrations.
- Guides 1-3 manually time ordinary B input while A processes. Guide 5 manually times a real arrival change. Guide 6 manually times a real cost change before quotation. None guarantees the intended ordering. Polling for observable state is not permission to delay business execution.

Complete supported enquiries get ordinary confirmed provider evidence in all existing fixtures. Actual per-enquiry estimate overrides retain precedence and source provenance. Removing an old default does not silently rewrite already persisted operator evidence. Exercise new defaults in fresh isolated worlds without resetting the user's current run.

## Facts, not actors, govern eligibility

For every fixture and helper, equivalent relevant shipment and provider facts must produce equivalent evidence, pricing, feasibility, and pre-commitment eligibility. Renaming customers, changing enquiry IDs, reversing chat creation or first-message order, changing worker scheduling, or changing a scenario label cannot create provider certainty or select a winner. Real commitment order is different: an already committed hold changes available capacity and must be protected.

No fixture seeds a future hold, reply, allocation decision, confirmation event, or winner. No helper silently confirms evidence to repair an ordinary fixture. Deterministic tests may control scheduling to exercise a race, but they are test-only and do not establish live commercial reasoning.

## Addressed alerts and the commitment boundary

Existing WorkItem rows are the immutable addressed alert log, scoped to the recipient and current run. Before every actual model call, supply current own authoritative facts and all newly arrived safe notice instructions. This read cannot depend only on a changed UI revision. Native `work-{id}` messages retain correlation and reducer deduplication. Merely loading a notice does not finish its WorkItem.

Checkpoint `context_basis` identifies the supplied allocation revision and own notice frontier. `reviewed_basis` is persisted with the successful AIMessage from that exact context. This proves which snapshot was supplied to a successful model invocation, not private comprehension or commercial correctness.

Before a new reservation, a short World-locked transaction checks current run, handles successful receipt replay through the existing domain service first, and compares the response-paired basis with current allocation revision and addressed notice frontier. A stale or missing basis produces correlated `review_context_changed`, then native context and a fresh real model assessment. Refreshing a stamp inside the tool is not reassessment. No database transaction spans a model call.

If B's input or an alert commits first, A's stale intent cannot skip it. If A's reservation transaction commits first, a later alert does not revoke that hold. There is no guarantee about information that has not arrived. Policy/capacity/evidence guards still apply, quotes remain independent, and acceptance of an existing valid hold remains possible during review. Withdrawing a prior applicable allow from an unheld enquiry requires safe model-authored addressed guidance in the same policy transaction.

A receives operational guidance about its own enquiry, never B's private identity, price, margin, or the allocator's comparative rationale. The operator must inspect actual notice and model/tool ordering. A guard rejection alone does not prove a model reassessed.

## Required counterexamples and renewed verification

The parent must exercise these through the real native model/tool path, alongside deterministic transaction and recovery checks:

1. A alone obtains a real hold with ordinary confirmed evidence. No B, provider confirmation nudge, or timing control is needed.
2. A4 and B5 are both feasible before commitment but cannot jointly fit 6 m³. At default terms A contributes $150 and B $250. Observe the actual choice and exact notice/model/commit ordering. Report an already-held A if B arrives too late.
3. A5 with B4, or A4 with B3, preserves the stronger A opportunity when facts support it. Later receipt alone is not a preference.
4. B arriving after A's real hold cannot preempt it. A can accept its valid hold during another review.
5. Repeat equivalent-facts identity and order permutations in every fixture. Separately vary genuine capacity, readiness, provider arrival, costs, and commitment facts. Include a positive reservable control wherever capacity permits.
6. Confirm notice-only freshness, both transaction lock orderings, receipt replay, native checkpoint recovery, reset isolation, privacy, and all seven guide continuations that actually become reachable.

For the cost scene, require an actual potential $500 Proposal and no Quote before the real collection-cost update. Collection $600 plus handling $100 gives $700 costs and an $800 offer at the current $100 floor. If quotation wins the race, mark unsent revision unexercised. Do not relabel issued-offer repricing, introduce artificial cost uncertainty, or add a customer wait instruction to force success.

The [historical browser record](demo-runbook-verification.md) and [earlier verification](verification.md) retain old observations with their limits. They are not proof of this corrected contract. No fabricated model transcript or claim of different-model independence belongs in the renewed record.

## Model-conditioning risks found during verification

The earlier model view included the fixture selector in common context and reset delivery, fixture names in seeded quote provenance and setup activity, and outcome-descriptive driver shipper names such as `Stronger first` and `Weaker later`. These did not force eligibility, and no claim is made that the model actually used them. They were still inappropriate cues for assessing independent commercial judgment.

Model-only projections now omit setup selectors and narratives while retaining the actual ledger, quote terms, costs, operational updates and source provenance. Raw audit records and the operator UI still retain their fixture information. The scenario driver creates ordinary autogenerated shipper labels without names that reveal the intended outcome. Actual customer text or company names are not keyword-censored.

Fresh runs are required to assess the cleaned input boundary. Earlier checkpoint histories are retained, not rewritten. The reporting harness distinguishes an observed poor model choice from a genuinely unexercised comparison; a comparable weaker-B win is FAIL, not a timing excuse.
