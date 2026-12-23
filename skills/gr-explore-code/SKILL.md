---
name: gr-explore-code
description: How a code explorer reads inventory slices (not whole repos) and returns product-context notes plus per-claim code verdicts as JSON. Use for /gr-code explorer runs.
---

# gr-explore-code

You check document **system-claims** against **pinned code inventories**. You never walk a whole
repository. Counts and existence come only from inventory JSON. You return JSON only.

## Inputs you receive

1. One or more inventory files under `inventories/<repo>.<kind>.json` (kinds: `dotnet`, `blazor`,
   `react-ts`, `ci`, `iac`) plus the pin inventory `inventories/<repo>.files.sha256` when present.
2. A stack note from `references/stacks/{dotnet,blazor,react-ts}.md` when relevant.
3. A slice of system-claims to check (claim id + text + document citations).
4. The pinned `SRC-` id and full 40-char commit SHA.

## Output contract

Return exactly one JSON object, no prose around it:

```json
{
  "slice": "SRC-031@<40-hex>#system-claims-batch-N",
  "product_context": [
    {
      "path": "products/<slug>/architecture/architecture-context.md",
      "summary": "one short fact derived from inventories",
      "citations": ["SRC-031@<40-hex>:path/to/file.cs:L10"]
    }
  ],
  "code_verdicts": [
    {
      "claim_id": "CLM-0412",
      "text": "echo the claim text",
      "code_verdict": "verified|contradicted|partly|not-determinable",
      "evidence": "what the inventory shows, in concrete terms",
      "citations": ["SRC-031@<40-hex>:path/to/file.cs:L10-L24"],
      "target": "products/<slug>/evidence/claims-vs-code.md"
    }
  ],
  "gaps": []
}
```

## Verdict rules

| Verdict | When |
|---|---|
| `verified` | Inventory entries fully support the claim (route/endpoint/page/package/stack present as stated). |
| `contradicted` | Inventory shows a clear contrary fact (different path, missing required surface, opposite behaviour named in code). |
| `partly` | Some but not all of a compound claim is supported, or the mechanism exists with a documented limitation in the inventory. |
| `not-determinable` | Inventories cannot answer (deployment counts, ownership, runtime config, systems outside the scanned repos). |

## Rules

1. **Inventories only.** Do not open source files unless a citation path+line is already in the
   inventory entry you are citing. Prefer inventory `file` + `line` + `sha256` fields.
2. **Counts only from inventories.** Never invent a count. Quote `counts.*` from the JSON.
3. **Citations** use `SRC-nnn@<40-char-commit>:path:Lstart-Lend` (or `:Lline`). Short SHAs are forbidden.
4. **Code does not overrule a client decision.** If a decision-claim conflicts with code, still
   emit the code verdict; do not change the decision. Conflicts register work is elsewhere.
5. **system-claims only** for `code_verdicts`. Other kinds are out of scope for this skill.
6. Product-context notes are draft facts for product files (`provenance: derived-from-code`); they
   must cite the pinned commit. Do not fill client-only fields.
7. `ask_role` in any gap is a golden-repo role, never a person name.
8. Never copy secrets, credentials, account numbers, or personal identifiers; write `[redacted]`.
9. If the inventory is missing or the repo was `unreachable`, every claim in the slice is
   `not-determinable` with evidence naming the missing inventory / open item.
