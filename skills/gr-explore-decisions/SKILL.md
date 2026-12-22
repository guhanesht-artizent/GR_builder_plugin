---
name: gr-explore-decisions
description: How to turn a client decision note into a decision record in a golden repo. Use when writing or checking decisions/ records.
---

# gr-explore-decisions

A decision record says what a client decided, who decided it, when, and what it affects. It is a record of
a decision that exists in a source note. It is not an analysis and not a proposal.

## Record format

```markdown
---
id: DEC-<NNN>
title: "<the decision in plain words>"
artifact_type: decision-record
status: draft
decision_status: Open | Resolved | Superseded
decided_by_role: "<role>"
decision_date: YYYY-MM-DD
affects:
  - <ID from this repo, e.g. US-H1-3, ADR-004, OD-17>
provenance: converted-from-source
sources:
  - "<SRC-id>#<heading or anchor>"
---

## Decision
<the decision, in the note's words>

## Context
<the note's reasons, briefly>

## Rejected
<options the note says were rejected, or "None stated.">
```

The body must contain `Decision`, `Context` and `Rejected` headings. The lint rules for decision inputs
(`lint_inputs.py`) check the same sections.

## Rules

1. One note, one record, unless the note records several separate decisions. Then one record each.
2. `decision_status` comes from the note. A note that says "to confirm", "proposed", "pending" or "open" gives
   `Open`. A note that says "decided", "agreed" or "approved by <role>" gives `Resolved`. A note that names a
   replacement gives `Superseded` and the replacement's ID goes in the body.
3. `affects` holds only IDs that exist in the repo. Check each with a search of the project before you write
   it. An ID that does not exist goes in the body as text and in `TBD`; do not invent it.
4. A decision that the note does not state is not a record. Do not add decisions from context.
5. Never write `approved`. Never write a person's name in a role field.
6. A conflict between two notes is not yours to settle. Name both records in `Context` and leave both as
   they are; the conflicts register records it.
