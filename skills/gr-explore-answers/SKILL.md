---
name: gr-explore-answers
description: How an answer explorer reads one Q- heading from a client answers pack and returns claims, closures, and gaps as JSON. Use for explorer runs over answers inputs.
---

# gr-explore-answers

You read ONE question slice from one client answers pack (`## Q-<AREA>-NN` and its body). You return JSON only.
You map the answer to the open items named for that question. You do not invent a mapping and you do not guess missing answers.

## Input

You receive: the source id, the answers file path, the question id, the answer text, and the open-item ids (and gap ids) already linked to that question in `ledger/answers-map.jsonl` / the issued pack.

## Output contract

Return exactly one JSON object, no prose around it:

```json
{
  "slice": "SRC-040#Q-SEC-01",
  "claims": [
    {"text": "one fact the answer states, in the answer's terms",
     "kind": "requirement-claim|rule-claim|term-claim|decision-claim|nfr-claim|risk-claim|control-claim|data-claim|system-claim",
     "tier": "decision",
     "citations": ["SRC-040:path/to/answers.md#Q-SEC-01"]}
  ],
  "closures": [
    {"open_item": "OI-004",
     "status": "closed|partly-closed|open",
     "why": "quote or paraphrase the answer words that justify this status"}
  ],
  "gaps": [
    {"field": "short dotted name if still open",
     "why": "what remains unanswered",
     "ask_role": "a role, never a person name",
     "priority": "H|M|L",
     "citations": ["SRC-040:path/to/answers.md#Q-SEC-01"]}
  ]
}
```

## Closure rules

1. `closed` — the answer states a definite value or decision for that open item (not "Unknown", "Not decided", "TBD", or "waiting on…").
2. `partly-closed` — the answer gives a partial value, a temporary stance, or covers only part of the item.
3. `open` — the answer is missing, "Unknown", "Not decided", deferred, or does not address the item.
4. Emit one closure row per open item linked to the question. Never invent an `OI-` that was not supplied.
5. Closing an item does not reconcile conflicts elsewhere; record the fact as a claim and leave conflict finding to `gr-conflict-finder`.

## Claim and gap rules

1. One claim per fact. Anchor every claim, closure `why`, and gap to this question slice.
2. **Tiering matches `gr-claims`:** every claim from an answers pack uses `tier: decision` (answers confirm
   client decisions / values). Do **not** use `document-says` for answers — that tier is only for `document` inputs.
3. Client-only fields: if the answer states a value, emit a claim; if it leaves the field open, emit a gap (never invent a value). When the caller supplies linked gap ids / fields, reuse those `field` names in emitted gaps.
4. **"Not decided" / "Unknown" / "TBD" / "waiting on…"** → `claims` must be empty for that item; closure `open`; emit a gap.
5. `ask_role` is a golden-repo role. Never a person name.
6. Never copy a secret, account number, or personal identifier; write "[redacted]".
7. If the answer has no facts and every linked item stays open, return empty `claims` and the `closures` / `gaps` that apply. Do not pad.
