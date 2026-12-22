---
description: Draft connecting artifacts from the claims ledger (glossary, domain model, rules, NFRs, risks, traceability). Status draft; every fact cites a CLM id.
argument-hint: --repo PATH [--project SLUG] [PATH...]
---

1. Confirm `ledger/claims.jsonl` exists under the repo. If missing, stop and tell the user to run explorers / `ledger.py` first.
2. Start the `gr-writer` agent with the repo path, project slug (if given), and any explicit artifact paths. If no paths are given, ask it to draft from ledger claims into the product domain stubs that have supporting claims: `domain/glossary.md`, `domain/domain-model.md`, `domain/business-rules.md`, plus any NFR / risk / traceability stubs the caller named.
3. After the writer finishes, show the paths written and the claim ids used. Do not set `status: approved`. Do not resolve conflicts in prose.
