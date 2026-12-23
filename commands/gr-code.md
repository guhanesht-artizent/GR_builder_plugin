---
description: Pin code repos, run adapters into inventories, explore system-claims vs code, assemble claims-vs-code.md.
argument-hint: --repo PATH --product SLUG [--source PATH --name NAME] [--commit 40HEX|--ref REF]
---

1. **Pin (script):** For each code source (caller args or register entries of `type: code-repo` still
   needing a pin refresh):  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/pin.py" --repo <repo> --source <url-or-path> (--commit <40hex> | --ref <ref>) [--local <clone>] [--name <name>] [--project <slug>]`  
   Short SHAs are rejected. Unreachable repos get an open item; do not claim their code.

2. **Adapters (script):** Deterministic inventories only — no model calls:  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/adapters/run.py" --source <clone-or-path> --out <repo>/inventories --name <name> [--kind …]`  
   Writes `inventories/<name>.{dotnet,blazor,react-ts,ci,iac}.json` (kinds auto-detected). Each entry
   carries per-file SHA-256.

3. **Explore (agent):** Collect `system-claim` rows from `ledger/claims.jsonl` that lack
   `code_verdict` (or a caller-named subset). Batch them (small batches). For each batch, start
   `gr-code-explorer` with the inventory paths, stack note name, `SRC-` id, and full commit SHA.
   Write each JSON result to `ledger/explorer/code-<batch>.json`.

4. **Product context:** When the explorer returns `product_context`, draft or update the named
   product files under `products/<slug>/` as `status: draft`, `provenance: derived-from-code`,
   citing the pin. Never set `approved`. Never fill client-only fields.

5. **Assemble (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/claims_vs_code.py" --repo <repo> --product <slug> --verdicts <repo>/ledger/explorer --source-id <SRC> --commit <40hex>`  
   Updates `products/<slug>/evidence/claims-vs-code.md`.

6. Report inventory kind counts, verdict tallies, and any `not-determinable` claims. Do not
   reconcile contradictions with decisions.
