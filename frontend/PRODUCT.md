# Freight-forwarder UI preview

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Implementation choice delegated by the current request: Vite, React, TypeScript, plain CSS. No backend, external APIs, agent engine, or full frontend integration in this phase.

## Users

One demo operator impersonates multiple shippers in independent chats and observes the forwarder's decisions. They also trigger external events.

## Product Purpose

Make the difference between an enquiry, reserved capacity, and a confirmed booking immediately visible. Show how new evidence changes an enquiry's outcome without breaking existing commitments.

## Operating Context

Three pages: Chats, Dashboard, Events. Shared manual simulation time, synthetic starting scenarios, five-minute default reservations. Each chat represents one shipper/enquiry; pasted text only, no guided intake. Reset restores the selected starting dataset, not a scripted sequence.

## Capabilities and Constraints

This phase is UI only: local chat composition, navigation, selection, event forms, capacity visualization, and explicit synthetic state previews. No automatic or fabricated agent answers, extraction, optimization, backend persistence, or production integration. Show a persistent UI preview / synthetic data notice. Supplied examples are illustrative, not evidence of an implemented agent. User explicitly requires all UI implementation be delegated to subagents; parent owns planning and verification.

## Evidence on Hand

../docs/freight-forwarder-demo-world.md and ../docs/freight-forwarder-demo-ui-spec.md plus the current conversation. Newest requirements override older wording: default holds are five minutes and chat accepts pasted free text.

## Product Principles

- Commitments are distinct from pending interest.
- Capacity and evidence explain the outcome, not decorative analytics.
- Customer conversations exclude other customers' private details.
- No fake thinking, predictions, or live-agent claims.
- Keep UI-only controls honest and ready for later integration.
