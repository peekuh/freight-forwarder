# Freight Forwarder — Forwarding Desk

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Vite, React, TypeScript and plain CSS. Connected to Django + Django Ninja + PostgreSQL through same-origin `/api` requests and SSE; native LangGraph with a configured real model owns agent sessions and decisions.

## Users

One demo operator impersonates multiple shippers in independent chats, observes the forwarder's decisions and triggers external evidence changes.

## Product Purpose

Make enquiries, price quotes, reserved capacity and confirmed bookings immediately distinguishable. Show how new evidence changes an enquiry's outcome without breaking existing commitments.

## Operating Context

Three pages: Chats, Dashboard, Events. Shared manual server simulation time, four selectable starting fixtures, five-minute default holds. Each chat represents one shipper/enquiry; pasted free text only, no guided intake. Requests are persisted immediately and evaluated asynchronously. Reset restores the selected seed ledger in a new run; it does not script future decisions.

## Capabilities and Constraints

All freight facts come from the backend snapshot. Actions submit UUID command IDs and the current run ID, then refresh server state. SSE updates expose persisted agent progress and replies while other chats remain usable. Quote validity and reservation expiry are independent; capacity uses authoritative booked/reserved/available values, with no optimistic allocation or masked overbooking. Historical seed data is labelled separately from live agent, operator, system and customer activity.

Navigation, selection, drafts and event-form inputs stay local. There is no browser-owned freight ledger or seeded fallback. Loading, disconnection, submission failure, missing model configuration, offline worker and runtime errors are visible. Local collection-provider fixtures supply evidence; no real carrier integration, payments, authentication product or uploads are introduced.

## Evidence on Hand

`../docs/implementation-contract.md` is the authoritative HTTP/snapshot contract. `../docs/freight-forwarder-demo-world.md` and `../docs/freight-forwarder-demo-ui-spec.md` explain the freight world and existing interaction design. Earlier `.impeccable/review/` captures are visual references, not connected-runtime verification.

## Product Principles

- A quote prices service; only a separate reservation holds space; only customer-backed confirmation creates a booking.
- Capacity and evidence explain the outcome, not decorative analytics.
- Customer conversations exclude other customers' private details.
- No fake thinking, predictions, seeded future decisions or fabricated model replies.
- Be explicit about server authority, connection state and actual worker status.
