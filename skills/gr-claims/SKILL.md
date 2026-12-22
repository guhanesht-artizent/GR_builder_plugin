---
name: gr-claims
description: Shared claim, citation, evidence tier, conflict, and gap rules for all golden-repo explorers, the synthesis writer, and the verifier.
---

# gr-claims

Every explorer, the synthesis writer, and the verifier follow these rules.

## Claim shape (`claim.schema.json`)

Each fact is one JSON object. `ledger.py` assigns `id` (`CLM-0001`, ...); explorers omit `id`.

```json
{
  "kind": "requirement-claim|rule-claim|term-claim|decision-claim|system-claim|nfr-claim|risk-claim|control-claim|data-claim",
  "text": "One atomic fact in the source's own terms.",
  "tier": "document-says|decision|code-verified|reference",
  "citations": ["SRC-012:path/to/file.md#heading-slug"]
}
```

### Kinds
- `requirement-claim` — functional requirement, epic, story, use case, UAT expectation, scope item
- `rule-claim` — business rule, threshold, calculation, eligibility or workflow constraint
- `term-claim` — domain term or glossary definition
- `decision-claim` — a stated decision (what was decided, status, what it affects)
- `system-claim` — claim about an existing or target system's behavior, API, data, or capability (checked against code)
- `nfr-claim` — availability, latency, throughput, security, privacy, or operational non-functional requirement
- `risk-claim` — identified risk, dependency, or mitigation
- `control-claim` — governance, security, compliance, or audit control
- `data-claim` — data entity, retention, classification, or authoritative system

### Evidence tiers
- `document-says` — extracted from a client `document` Markdown input
- `decision` — extracted from a client `decision` note or confirmed answer that sets a decision
- `code-verified` — derived from a pinned code repository (full 40-char SHA)
- `reference` — extracted from a dated `reference` snapshot (unpinnable external source)

### Citations
- Markdown inputs: `SRC-nnn:repo/relative/path.md#heading-slug` (table rows cite the row ID in `text` and the table's heading as the anchor).
- Code inputs: `SRC-nnn@<40-char-commit-sha>:path/to/file.cs:L10-L24`. Short SHAs are forbidden.

## Non-negotiable rules

1. **One claim per fact.** Never bundle multiple independent facts into one claim.
2. **No invented client facts.** Client-only fields (`customer`, `risk_tier`, `deployment_profile`, role owners, `authoritative_systems`, `regulatory_scope`, `kpi_targets`, `retention`, `risk_appetite`, `security_baseline`, `policy_index`) must never be guessed. If a source leaves one open, emit a gap; if a source states a value, emit a claim with the matching tier.
3. **Never reconcile conflicts.** If two sources disagree (counts, scope, terms, timelines), record both claims; `gr-conflict-finder` logs the conflict unresolved with stated precedence and an owner role.
4. **Raise gaps with a role, never a person.** Use a golden-repo role (`Golden Repo Steward`, `Product Owner`, `Solution Architect`, `Delivery Lead`, `Security Lead`, `Privacy/Compliance Lead`, `Data Owner / Steward`, `Quality Lead`, `Agent Owner`, `Operations Owner`).
5. **Redact restricted data.** Never copy secrets, credentials, account numbers, payment card numbers, or personal identifiers into claims or gaps; write `[redacted]`.
6. **Draft only.** Tool-written synthesis is always `draft` and cites `[CLM-NNNN]` on every factual sentence.
