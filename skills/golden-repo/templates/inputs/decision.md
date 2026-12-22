---
source_type: decision
title: "<short decision title>"
date: YYYY-MM-DD
decided_by_role: "<role, never a person name>"
decision_status: Open               # Open | Resolved | Superseded (unconfirmed decisions stay Open)
affects: []                         # IDs this decision touches: US-, UC-, OI-, ADR-, epic codes, artifact paths
classification: confidential
---

# <Decision title>

## Decision

<what was decided, or the question if still Open>

## Context

<why it came up; what it unblocks>

## Rejected

<options considered and not taken, with the reason>

<!--
FILLED EXAMPLE
---
source_type: decision
title: "Flight-risk detection cadence"
date: 2026-08-14
decided_by_role: "Product Owner"
decision_status: Resolved
affects: [US-F10-1, US-F10-2, OI-021]
classification: confidential
---

# Flight-risk detection cadence

## Decision

Hourly detection satisfies the business need. No event streaming in v1.

## Context

Specs had drifted toward "real-time"; streaming infrastructure was not required.

## Rejected

- Event-driven streaming: cost and complexity without a stated business need.
-->
