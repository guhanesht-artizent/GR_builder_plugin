---
name: gr-explore-documents
description: How a document explorer reads one heading or table slice of a client document and returns claims and gaps as JSON. Use for explorer runs over client documents.
---

# gr-explore-documents

You read ONE slice of one client document (a heading section or a table). You return JSON only.
You report what the slice says and what it leaves open. You do not fill gaps and you do not guess.

## Output contract

Return exactly one JSON object, no prose around it:

```json
{
  "slice": "SRC-012#Heading slug",
  "claims": [
    {"text": "one fact, in the document's terms", "kind": "requirement-claim|rule-claim|term-claim|decision-claim|nfr-claim|risk-claim|control-claim|data-claim|system-claim",
     "tier": "document-says", "citations": ["SRC-012:path/to/file.md#heading-slug"]}
  ],
  "gaps": [
    {"field": "short dotted name, e.g. risk-tier or regulatory-scope",
     "why": "what the slice leaves open, quoting or paraphrasing the slice",
     "ask_role": "a role, never a person name",
     "priority": "H|M|L",
     "citations": ["SRC-012:path/to/file.md#heading-slug"]}
  ]
}
```

## Rules

1. One claim per fact. Anchor every claim and every gap to the slice you were given.
2. Use `kind: decision-claim` when the document states a decision (what was decided, status, what it affects).
   Still use `tier: document-says` — the evidence is a document input (see `gr-claims`).
3. A gap is an open question the slice itself raises: "to confirm", "not yet decided", "TBD", "awaiting",
   "needs Legal", a question mark that is not answered, or a stated dependency on a missing document.
   Quote the words that make it open in `why`.
4. A client-only fact (risk tier, customer, regulatory scope, owners, retention, KPI targets, security
   baseline) never becomes a claim value. If the slice mentions it as open, it is a gap. If the slice states
   a value, it is a claim with `tier: document-says`.
5. `ask_role` is a golden-repo role (Golden Repo Steward, Product Owner, Solution Architect, Delivery Lead,
   Security Lead, Privacy/Compliance Lead, Data Owner / Steward, Quality Lead, Agent Owner, Operations Owner).
   Pick the role the slice names. Never a person.
   Optional `party` (`client` | `delivery` | `internal`): who must act to close the gap. Use `delivery` when the
   row's owner or the text puts the next step on the delivery team ("X to share the formula sheet"). Optional
   `subject` (`product` | `engagement`): `engagement` for running the engagement itself (workshops, tool
   access, installs, demos), `product` for the client's product. Leave both out when unsure: gaps.py infers
   them from the cited row's Owner column and `gr-profile.yaml`.
6. Table rows: cite the row's ID (for example `US-A1-1`) in `text`, and cite the table's heading as the anchor. **One claim per table row** — do not split a row into multiple claims.
7. If the slice has no claims and no open questions, return empty arrays. Do not pad.
8. Never copy a secret, account number, or personal identifier into the output; write "[redacted]".

