---
description: Draft connecting artifacts from the claims ledger (glossary, domain model, rules, NFRs, risks, traceability). Status draft; every fact cites a CLM id.
argument-hint: --repo PATH [--project SLUG] [PATH...]
---

1. Confirm `ledger/claims.jsonl` exists under the repo. If missing, stop and tell the user to run explorers / `ledger.py` first.
2. If no paths are given, run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/placement.py" --repo <repo> [--project SLUG] --write`.
   It sets `target` on each claim from the repo's structure. Report its unplaced counts: they show content the
   structure has no page for (suggest a slot in `.gr/structure.yaml`, do not invent one).
3. Start the `gr-writer` agent with the repo path, project slug (if given), and any explicit artifact paths. If no
   paths are given and placement placed claims, ask it to draft every target page from the claims placed on it.
   If the structure places nothing (the standard structure declares no `kinds`), ask it to draft the product
   domain stubs that have supporting claims: `domain/glossary.md`, `domain/domain-model.md`,
   `domain/business-rules.md`, plus any NFR / risk / traceability stubs the caller named.
4. After the writer finishes, show the paths written and the claim ids used. Do not set `status: approved`. Do not resolve conflicts in prose.
