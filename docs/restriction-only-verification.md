# Restriction-only verification

This record is historical relative to customer-confirmed holds. Its executed checks, automatic-hold outcomes and operator-state observations below are preserved, not rerun or claimed as new passes. They do not verify the required hold_message_id boundary or details-only quote and hold question. Parent owns new consent verification and the current operator state.

## Implemented contract

Verified against the working tree based on `22fd0ff5a55eb95c5478b8aa558a69055a9e9bb1`. Normal enquiry assessment, quoting, holds and fresh renewal do not require an orchestrator policy publication or positive grant. `World.policy.restrictions` is a complete sparse list of actual `wait` or `needs_evidence` vetoes. Empty or unrelated restrictions impose no orchestration block. Explicit clearing notifies affected active handlers and returns judgment, not a reservation command.

The obsolete global review column and transport field are removed. Own pending input, current quote/estimate/proposal, margin, deadline, actual capacity, fresh renewal interest, reset and receipt checks remain. Native response-paired arrived-notice freshness is preserved. Existing valid holds remain protected. Quotes are observations for the orchestrator, not approval requests. No actor-order handicap, fixture cue, execution pause, forced delay or guaranteed winner was added.

## Deterministic and build checks

- PostgreSQL/native/domain suite: **114 tests passed**. Coverage includes no-policy holds, other pending input independence, matching and unrelated vetoes, clear-with-notification, fresh/old/status/foreign/other-quote renewal evidence, supplied/missing renewal-ID correction, concurrent capacity, receipt/reset/native recovery, neutral model views and migration preservation.
- `makemigrations --check --dry-run`: no changes detected.
- Frontend TypeScript/Vite production build: passed.
- Two independent source-review sessions identified and then confirmed fixes for a supplied-ID renewal classification wait and a post-hold restriction being misreported as precommit comparative selection. Those reviews did not rerun models or tests.

## Real UI renewal without approval

Isolated database `freight_exception_only_22fd`, actual frontend on port 5468, API on 8002 and real `gpt-6-luna` model. Run `0f2ee472-413b-4595-891d-ad7411aec173`.

1. A supplied a normal 4 m³ Singapore to Rotterdam request and asked for a brief hold. It received reservation `65c0f4f9-bb08-4083-95fa-d3d3619bdaf7`, expiring at 09:05 UTC.
2. The operator advanced six simulated minutes through Events. The old reservation became expired.
3. A asked whether the hold was still active. The agent answered that it expired. No reservation was created from that status question.
4. A explicitly asked for a new hold at the same price and dates. The agent classified that source as `renewal_request`, revalidated, and created reservation `c45801ff-17e8-46f1-81f2-eacda42d89e5`, valid from 09:06 to 09:11. The old reservation stayed expired.
5. Native evidence contains **zero policy publications** for this run. Renewal did not wait for a positive orchestrator decision. Two early targeted refresh notices were observed during ordinary intake; the subsequent prompt refinement explicitly leaves working ordinary intake alone. The successful hold/renewal itself did not depend on those notices or any veto clearance.

Evidence is `local://restriction-renewal-evidence.json` and screenshot `/tmp/omp-sshots-15a8ddf145144dc6.webp`.

## Natural competition outcomes

Two different once-run probes exercised normal scheduling, not a forced B win:

| Probe | Run | Reported outcome |
|---|---|---|
| B5 after A4 assessment | `3ad183e4-de9a-4560-9f9b-81af66dc5272` | A acquired the first real hold. No precommit comparative restriction was published. Comparative selection was UNEXERCISED; the earlier commitment remained valid. |
| Lower-value B4 after A5 assessment | `618ad5e9-cf67-4b0b-a957-1bcd9e9e9333` | The first hold lacked a correlated successful precommit restriction based on both ready opportunities. Reported UNEXERCISED, not proof of an orchestrator comparison. Settled policy was empty. |

Evidence is `local://restriction-smoke-1.json` and `local://restriction-smoke-worse-b.json`. No trial was retried until the preferred winner appeared. A real restriction after a local hold cannot be credited as prior comparative selection.

## Actual veto and clearance on an isolated original-state copy

A private PostgreSQL backup of the real operator database was restored into `freight_restriction_replay`, then migrated. This was not a reset fixture or an invented restriction. It retained run `04738897-bbca-480f-aef5-c0751b95af2b`, A's expired 4 m³ hold, B's actual active 5 m³ hold, and the real A restriction. Replay tracing was disabled so these test messages could not append to the original Phoenix sessions. The primary database did not receive them.

- A made an actual fresh request for the same hold. Its real model processed the source and waited with 1 m³ available and the current restriction. No A hold was created. It did not send a redundant new public reply; an initial response-count wait timed out, then the processed/waiting state was inspected. The request was not replayed or silently changed.
- B then explicitly declined its hold through the ordinary customer-message API. Its agent released the existing reservation.
- With 6 m³ restored, the real orchestrator published an empty restriction snapshot at event **2395** and sent notice **761** explaining the restriction was removed, not that a hold already existed.
- A revalidated its own current request and created a new 4 m³ reservation `e28b7b9b-392f-418a-8038-eb7d5bc4e0a7`. Its original hold stayed expired. B's original hold stayed released.

This proves real handler respect for a particular existing veto, real event-driven clearing after its grounds disappeared, and independent handler action after the clearing notice. It is not proof that a fresh competing enquiry will always be restricted before another agent commits.

Evidence is `local://restriction-actual-state-replay.json`.

## Primary cutover and preservation

The old primary stack was stopped before applying `0003_sparse_restrictions`. A private custom-format rollback backup is `/tmp/freight-before-restriction-cutover.dump`. It was not committed. The reverse migration does not reconstruct removed positive grants; use the backup for a full rollback rather than assuming reversal restores the old protocol.

Before restarting, an exact row comparison confirmed unchanged chats, enquiries, containers, estimates, proposals, quotes, reservations, booking, customer messages, receipts, activities, AgentSession and WorkItem rows. All **2,363 existing raw events** remained unchanged. Only World policy/revisions and one migration event changed. Counts included 3 chats, 3 reservations, 1 booking, 14 messages, 421 receipts and 749 work items. Native checkpoint history is not rewritten.

The primary app now runs at http://localhost:5467 with a healthy worker. The same run UUID, historical 24 m³ booking and active 5 m³ reservation `81ed9519-6ade-41df-8f96-f93ad2802fb7` were preserved. No operator reset or test decline was applied there.

Old restrictions were retained by structured action, not parsed free-text reasons. The migration event gives the new orchestrator an opportunity to reassess legacy restrictions. Old message histories are retained, not retrospectively claimed free of previous approval instructions or setup metadata. Fresh requests use the new semantics.

## Limits and delivery

This is not an unconditional seven-scenario pass or proof of private model comprehension. Natural late information and local-first holds remain legitimate outcomes. Deterministic synthetic reporting fixtures test PASS/FAIL/UNEXERCISED classification and are not live business-agent decisions. UI no-policy renewal and the original-state clearance replay are distinct experiments.

The correction is committed locally. No push or pull request was requested. The decision trail is `/tmp/restriction-only-decisions.tsv`.

## Shipped UI integration and restart

On 17 October 2026, `git pull --ff-only origin main` completed before the correction commits. Main was already current at `7a9717af9877180f835e2449e57c29942782e4e2`. The Dashboard resolution retains the shipped evidence disclosure, bounded history and selected-enquiry status while removing the obsolete global review notice. The shipped structured chat rendering is unchanged.

`npm run build` passed after that resolution. The earlier 114-test result above was not rerun, and no new model scenario was invoked.

The primary stack was gracefully stopped and restarted through `make dev`. UI port 5467 and API port 8000 returned HTTP 200. `/api/state` reported `workerOnline: true` and `lastError: null`. Run `04738897-bbca-480f-aef5-c0751b95af2b` remained unchanged. Before-and-after API snapshots matched for simulated time, chats, enquiries, containers, quotes, estimates, all three reservations and the existing booking. No migration or database reset was needed for this restart.
