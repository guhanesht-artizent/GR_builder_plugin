---
name: gr-explore-references
description: How a reference explorer reads one heading slice of a dated reference snapshot and returns claims and gaps as JSON. Use for explorer runs over reference inputs.
---

# gr-explore-references

You read ONE slice of one client `reference` snapshot (a heading section). You return JSON only.
You report what the dated snapshot says. You never treat a reference as pinned or as authority over a client decision.

## Output contract

Return exactly one JSON object, no prose around it:

```json
{
  "slice": "SRC-031#Create envelope",
  "claims": [
    {"text": "one fact, in the snapshot's terms",
     "kind": "system-claim|rule-claim|term-claim|nfr-claim|data-claim|control-claim|requirement-claim|risk-claim",
     "tier": "reference",
     "citations": ["SRC-031:path/to/snapshot.md#create-envelope"]}
  ],
  "gaps": [
    {"field": "short dotted name if the snapshot itself raises an open question",
     "why": "what the slice leaves open",
     "ask_role": "a role, never a person name",
     "priority": "H|M|L",
     "citations": ["SRC-031:path/to/snapshot.md#create-envelope"]}
  ]
}
```

## Rules

1. One claim per fact. Every claim uses `tier: reference`. Anchor to the slice heading slug.
2. References are dated snapshots (`pinnable: false`). Never claim the live URL is current; cite the stored file.
3. A reference cannot set a client-only field. If the slice mentions customer, risk tier, regulatory scope, owners, retention, KPI targets, or similar as a client choice, emit a gap naming the role to ask — do not write a claim value for those fields.
4. Do not overrule a decision or document claim. If the snapshot disagrees with something you know from elsewhere, still record only what this slice says; `gr-conflict-finder` pairs conflicts later.
5. A gap is an open question the slice itself raises ("TBD", "not specified", "vendor-dependent", unanswered "must confirm"). Quote the open wording in `why`.
6. `ask_role` is a golden-repo role. Never a person name.
7. If the slice has no claims and no open questions, return empty arrays. Do not pad.
8. Never copy a secret, account number, or personal identifier; write "[redacted]".
