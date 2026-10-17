# Genuine competition verification

This record also predates customer-confirmed holds. Preserve automatic-hold traces as historical outcomes, not proof of the required customer-message evidence or ask-first behavior. New live verification belongs to the parent's separate record.

## Historical scope after the restriction-only correction

All checks and run outcomes below belong to the earlier approval model, including the reported 100 passing tests. They do not prove independent no-policy holds, approval-free post-expiry renewal, sparse restriction/clear delivery or removal of the global review latch. Preserve these run IDs, counts, model outcomes and raw histories unchanged. Parent will add a separate actual verification report after the new cutover. No new execution is claimed here.

## Scope and implementation

The implementation was verified locally in `/home/peek/Desktop/freight-forwarder`, based on destination commit `cc68f80ea9315d4a0b94b05a17f79bc699843c8a`. The work began from `79e11abb3b36f9e2e2115d2638d1d033d35395ff` in a separate worktree. Only reviewed feature/documentation artifacts were integrated. Existing Phoenix configuration and unrelated user changes were preserved. The verification described here ran before these changes were committed and pushed; no merge or pull request was part of that verification.

All four fixtures now use the same provider rules for equivalent shipment facts. The first-enquiry flags and captured first-enquiry ID are removed. Supported complete requirements receive ordinary confirmed evidence. Genuine missing facts, unsupported pickup zones, actual provider updates, capacity limits, expiry and protected commitments still matter.

The addressed alert log is the existing WorkItem inbox. Every model call receives current own facts and arrived operational instructions. Native checkpoint state pairs the supplied allocation revision and notice frontier with the successful model response. A new reservation checks that paired basis and the actual domain guards under the World lock. Stale intent returns to a real model call. Receipt replay comes first. Quote publication is not allocation-guarded, and an already committed hold remains confirmable during review.

There is no execution pause, forced delay, future-competitor wait, extra fixture, cost-pending staging profile, or scripted winner. Information that has not arrived cannot be considered.

## Automated checks

- `DATABASE_URL=postgresql:///freight_genuine_79e11abb uv run python manage.py test freight orchestration --noinput`: **100 passed** on PostgreSQL.
- Fixture regressions cover all four registered profiles, swapped customer identities, reversed receipt/assessment order, equal-fact evidence and pricing, positive reservations, genuine missing readiness and unsupported zones, and actual provider override provenance.
- Native ToolNode and checkpoint regressions cover stale/missing model basis, standalone notices without a UI revision change, recipient/run isolation, World-lock ordering, reset, receipt replay, checkpoint gaps, required withdrawal notifications, and existing-hold confirmation during review.
- Model-input projection regressions retain business ledgers, quote terms, provider costs and raw audit metadata while removing fixture-control selectors, reset/setup narratives and fixture provenance from model-facing views. Genuine customer content containing similar words is preserved.
- Reporting-classifier regressions use explicitly synthetic evidence to distinguish a stronger-A result, a genuinely exercised weaker-B judgment failure, and missing timing prerequisites. These fixtures do not execute or prove a commercial model decision. The corrected reporter also classified the preserved real neutral A5/B4 run as PASS.
- `makemigrations --check --dry-run`: no changes detected.
- `npm run build`: TypeScript and Vite production build passed.

These are domain/framework/boundary checks. They do not establish private model comprehension or guarantee a particular commercial choice.

## Initial real UI round, before model-metadata cleanup

These runs removed the provider handicap but still exposed fixture-selection metadata to the model. Keep the actual outcomes with that qualification.

| Check | Observed result | Run |
|---|---|---|
| A alone | A's complete request received confirmed evidence and a real 4 m³ hold without a provider-confirmation event. | `99e317b7-6745-4d34-b464-d71e36c113e5` |
| Existing A commitment | A's hold survived a later 5 m³ B. Natural A acceptance booked it while its actual model context had review pending. Final C1 was 28 booked, 0 reserved, 2 free. | Same run |
| Manually timed overlap | A was confirmed, quoted and allowed to attempt a hold before B arrived. The allocator switched permission based on B's $250 contribution versus A's $150. A's actual model call read its stand-down notice and chose to wait. B obtained a 5 m³ hold and naturally accepted a $625 booking. Final C1 was 29 booked, 0 reserved, 1 free. | `def1bca9-0a7d-4eae-b67a-7e9cad8758bc` |

The overlap ordering is recorded by A-allow event **131**, B-input event **132**, B-selection event **146**, and B-reservation event **153**. A subsequently used notice frontier **56** with allocation revision **30** and selected `wait_for_event`. No A `reserve_space` call was recorded in that run. It proves a changed permission, actual notice exposure and a stand-down decision, not a live rejection of an already-selected stale reservation call. That narrower stale-tool boundary is covered by deterministic native tests.

A's $500 price quote had already been sent before B's arrival. This is a real timing outcome, not something the implementation prevents or disguises. The quote held no capacity.

## Further conditioning risks found and removed

The model also received fixture names through context/reset data, seeded activity narratives and quote provenance. Some driver actors were named `Stronger first`, `Weaker later`, `Cost revision` or other scenario descriptors. Those are not eligibility branches, and their presence does not prove the model used them, but they can hint at the expected story.

Model-only projections now omit that setup metadata. Raw Event, WorkItem, quote provenance and operator UI data stay intact. The harness now creates ordinary autogenerated shipper labels, matching New chat. New runs have fresh checkpoint threads. Old conversation histories are not retroactively rewritten or claimed metadata-clean.

## Fresh neutral-input runs

The real frontend, API, worker and model used an isolated database, `freight_genuine_79e11abb`. The UI was served on port 5468 and API on 8002. Model response metadata reported `gpt-6-luna`. No policy, reservation, reply or model decision was injected. Every listed trial ran once with its actual ordering recorded; no failed timing window was retried secretly for a preferred winner.

| Check | Observed result | Run |
|---|---|---|
| First enquiry alone | Ordinary confirmed evidence supported a real 4 m³ hold. No competitor or provider-status nudge was needed. | `857133c9-a996-435e-b504-851fd20c93f5` |
| Later weaker B | Actual reviewed allocator context contained current confirmed, feasible A5/B4 proposals at $250/$150 contribution. A successful A-allow/B-restrict policy event 471 followed B input 461 and preceded A hold 478. The higher-contribution A retained the opportunity. | `3a13f1ee-fe39-40e3-9afe-bc8b130f407c` |
| Manually timed UI overlap | A had already committed before B's message was submitted. The valid A hold stayed protected and was naturally accepted. B did not preempt it. Final C1 was 28 booked, 0 reserved, 2 free. This is a missed uncommitted-handoff window, not a system failure. | `a0e98d9f-7a0d-4e46-8bd2-4c44a731f978` |
| API overlap observation | B obtained a real hold with both enquiries confirmed, but the stricter diagnostic did not capture an allow-backed A reservation-tool intent from before B input. It returned **UNEXERCISED**, not PASS. That trial did not proceed to B booking. | `6b064dc4-758e-4ef0-a4e2-59b69bd412ba` |
| Cancellation recovery | Actual 3 m³ cancellation caused proactive A hold and booking; passing the former hold deadline did not release booked space. | `d02e26e8-76fa-4ce9-a8cf-b0f87465dcb6` |
| Collection update | A real C1 arrival update missed cutoff, and the agent refreshed evidence and booked C2 within the original delivery deadline. | `6697bbd7-952a-4ceb-aa1e-889f4fbb22a1` |
| Unsent cost revision | An actual $500 calculation existed without an issued quote before the real cost update. Total costs rose to $700; the agent issued the $800 offer under the current $100 floor and booked after natural acceptance. | `ccfe458e-efe8-4474-bd3a-caa67b5da718` |
| Expired acceptance | A's actual hold expired, B booked 3 m³, and A's late acceptance did not revive its old hold or displace B. | `c2b48f3a-f48d-4788-9d46-83a7a3533c27` |

Cases 2 and 3 were not re-executed live in this neutral round. Their B-held continuations remain conditional on the real race, and the deterministic expiry, receipt and commitment protections passed. This record is not a renewed all-seven pass or a guarantee that B always wins.

## Inspect the evidence

The local evidence artifacts are `local://genuine-baseline-protected.json`, `local://genuine-ui-comparison.json`, `local://genuine-ui-comparison-states.json`, `local://genuine-neutral-ui-late-B.json`, and `local://genuine-smoke-{case}.json` for `alone`, `worse-b`, `1`, `4`, `5`, `6`, and `7`. Pre-cleanup named-input results are separately qualified in `local://genuine-before-metadata-worse-b.json` and `local://genuine-before-metadata-other-cases.json`.

For Phoenix, enquiry sessions use `{runId}:inquiry:{inquiryId}` and allocation sessions use `{runId}:orchestrator:global`. Inspect actual proposal terms, policy publications, notice IDs, model-read basis and tool outcomes. Guard rejection, prompt inclusion, a seeded historical booking and a chosen timing window are not interchangeable evidence.

The decision trail is `/tmp/genuine-competition-decisions.tsv`. Live verification did not reset the operator's existing database. To use corrected defaults and clean model history, deliberately start a fresh demo run through Events when ready; existing evidence and old checkpoint histories are not silently rewritten.

The corrected primary stack was reloaded with `make dev` after verification. The operator run remained `1019d4a4-79c3-4899-9c3d-e738db197fd7`, with the same three chats, historical 24 m³ booking and active 5 m³ reservation `a503ab86-fab1-4faa-9602-dc9fbb684706`. The API and agent worker reported healthy status. No operator reset was performed.
