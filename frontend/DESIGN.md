---
name: Forwarding Desk
description: A restrained operational workspace for commitments and evidence.
colors:
  teal: "#235953"
  rail: "#163d3b"
  workspace: "#f5f4ee"
  surface: "#fffefa"
  ink: "#202e2c"
  muted: "#5c6864"
  border: "#d8ded7"
  amber: "#a86616"
  reserved-fill: "#d39a45"
  available-fill: "#e6ebe4"
  danger: "#a9342c"
  selected: "#e9f0e9"
  focus: "#23736b"
  dialog-backdrop: "rgb(16 40 36 / 48%)"
typography:
  heading:
    fontFamily: 'Inter, "Segoe UI", Arial, sans-serif'
    fontSize: "26px"
    fontWeight: 650
    lineHeight: 1.2
    letterSpacing: "-0.025em"
  body:
    fontFamily: 'Inter, "Segoe UI", Arial, sans-serif'
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
  provenance: { fontSize: "10px" }
  metadata: { fontSize: "11px" }
  supporting: { fontSize: "12px" }
  compact-data: { fontSize: "13px" }
  minor-heading: { fontSize: "15px" }
  conversation-title: { fontSize: "16px" }
  section-label: { fontSize: "17px" }
  section-heading: { fontSize: "18px" }
  capacity-value: { fontSize: "19px" }
  dialog-heading: { fontSize: "20px" }
  brand: { fontSize: "21px" }
  mobile-chat-heading: { fontSize: "1.35rem" }
  brand-mark: { fontSize: "23px" }
  mobile-heading: { fontSize: "24px" }
  chat-heading: { fontSize: "1.65rem" }
rounded:
  panel: "8px"
  control: "6px"
  legend-swatch: "1px"
  capacity-strip: "3px"
  status: "4px"
  brand-mark: "5px"
  dot: "50%"
spacing:
  compact: "8px"
  mobile: "16px"
  workspace: "28px"
components:
  button-primary:
    backgroundColor: "{colors.teal}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "8px 13px"
---

# Design System: Forwarding Desk

## Overview

**North star: The Forwarding Desk.** Operate mode: a quiet, utilitarian workspace where commitments, pending capacity and changed evidence are easier to scan than decoration. Dark teal anchors navigation; warm light surfaces keep working data readable. This direction is fixed by the UI brief rather than a design tournament.

Key characteristics: compact controls, proportional capacity geometry, explicit seeded and live provenance, no invented analytics or agent activity.

## Colors

Teal marks booked capacity, selection and primary actions. Amber marks reserved capacity; every segment also has a text label. Warm neutral surfaces distinguish the workspace from records without heavy shadows. Deep ink and muted text form the reading hierarchy. Red is reserved for actual errors or destructive meaning, not ordinary pending evidence. The CSS variables in `src/styles.css` use the same token names as the frontmatter.

State shades are intentionally related rather than forced into one identical value across contexts. `.impeccable/design.json` records the shipped tonal values: deep teal action hover/press; green-tinted selected conversations, rows and local provenance; pale neutral disabled/inactive states; warm amber reservation and after-cutoff evidence; red destructive/error states. Form borders, subdued text, selection fills and rail text use their own contrast-appropriate shades. These are CSS literals, not extra globally exposed variables. The reset dialog's translucent backdrop is functional focus protection, not glass decoration.

## Typography

One familiar sans-serif stack serves data, headings and controls; Inter is a preference, not a downloaded dependency, and remains unchanged for functional clarity. Desktop page headings are 26px (Chats uses 1.65rem/26.4px); mobile headings are 24px (Chats uses 1.35rem/21.6px). Section headings range from 17–18px, conversation titles are 16px, minor headings 15px and base text 14px/1.5. Supporting text uses 13px (0.8125rem), 12px (0.75rem) and 11px (0.6875rem); 10px is limited to compact provenance. Capacity values use 19px, dialogs 20px and the rail wordmark/mark 21/23px. Page CSS uses rem equivalents of the same ramp. Dates and measurements use tabular numerals. No uppercase decorative labels, giant headlines or monospace costume.

## Layout

A 208px desktop rail sits beside a minmax(0, 1fr) workspace. Workspace padding is 28px; at 760px the rail becomes a compact top navigation and content padding becomes 16px. Connection/worker status and the manual server UTC clock are persistent. Data panels stack on small screens. Conversations maintain their own scrolling message region with a reachable composer. Desktop evidence should sit alongside the enquiry list rather than below decorative metrics.

## Elevation & Depth

Depth is tonal layering and quiet one-pixel boundaries, not shadows. No gradients or glass. Motion is limited to the existing dashboard capacity transition, new-message arrival, real working/submission dots and primary-action press feedback. Message arrival uses a 180ms opacity/6px translation with `--ease-out`; pointer presses use a 160ms transition to 0.97 scale. Working dots cycle opacity over 1.2 seconds to indicate continuing activity, not a predicted completion time. Opening a chat does not animate its existing history. Navigation and data tables stay still. Reduced-motion preferences disable all added movement and cycling; the textual activity label remains visible.

## Shapes

Shared panel radius is 8px. Controls use 6px corners; the rail brand mark 5px; status labels, inline feedback and compact mobile controls 4px; capacity strips and tight table/source controls 3px; capacity legend swatches 1px. The small connection dot uses 50%. These deliberately tighter data shapes are not rounded card scaffolding. Focus uses a three-pixel teal outline with three-pixel offset globally and a two-pixel outline in page controls; on the dark rail it is warm amber. Pills are only small status indicators, not page scaffolding.

## Components

Buttons use a consistent size, hover, active, pending and disabled treatment. Inputs have labelled, conventional native behavior. The persistent disclosure shows actual connection and worker status, with explicit loading, disconnected and error states. Navigation uses small authored 1.6px-stroke SVGs. Tables and evidence lists carry information directly. Separate quote and reservation messages preserve issuance-time commercial terms; changed schedules must not rewrite them. Reset is the one protected action that uses a confirmation dialog.

## Do's and Don'ts

- Do distinguish booked, reserved and available in labels as well as color.
- Do distinguish seeded historical records from live agent, operator, customer and system records.
- Do keep requests free-text and multiple shipper drafts independent.
- Do preserve promised terms while showing changed external evidence.
- Don't add KPI tiles, maps, fabricated confidence, decorative illustrations or fake agent replies.
- Don't imply local browser state is live operational authority.
