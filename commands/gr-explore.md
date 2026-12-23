---
description: Slice registered inputs and run explorers into ledger/explorer, then merge claims/gaps.
argument-hint: --repo PATH [--project SLUG] [--kind documents|answers|references|all]
---

1. **Slice (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/slice.py" --repo <repo> [--project <slug>] --out <repo>/ledger/slices.jsonl`  
   Only registered client inputs; real `SRC-` ids; tables split per row; prose after tables kept.

2. **Explore (agents):** For each slice in `ledger/slices.jsonl` (or a caller-named subset), start the matching explorer once per slice:
   - `document` → `gr-document-explorer`
   - `answers` → `gr-answer-explorer` (one `## Q-` at a time; pass linked OI/GAP ids from `ledger/answers-map.jsonl`)
   - `reference` → `gr-reference-explorer`  
   Write each JSON result to `ledger/explorer/<slice_id-safe>.json`.

3. **Merge (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/ledger.py" --in <repo>/ledger/explorer --out <repo>/ledger/claims.jsonl --existing <repo>/ledger/claims.jsonl`  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/ledger.py" --in <repo>/ledger/explorer --gaps-out <repo>/ledger/gaps-explorer.jsonl`  
   Then fold explorer gaps into the main ledger:  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/gaps.py" --repo <repo> [--project <slug>] --register`

4. Report slice count, explorer file count, claim count, and gap count. Do not reconcile conflicts here.
