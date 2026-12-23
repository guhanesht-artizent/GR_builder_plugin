---
description: Find what the repo lacks; write the gaps ledger; run conflict candidates; escalate to Opus when flagged.
argument-hint: --repo PATH [--project SLUG]
---

1. Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/gaps.py" --repo <repo> [--project <slug>] --register`.  
   Writes SPEC-shaped `ledger/gaps.jsonl` (`open_item` singular, `seen_in_sources` as `SRC-` ids) and reuses existing OI rows for the same field.

2. If `ledger/explorer/` has answer explorer JSON and a project slug is known:  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/ledger.py" --in <repo>/ledger/explorer --closures-out <repo>/ledger/closures.jsonl --apply-closures --repo <repo> --project <slug>`

3. **Conflicts (script, candidates only):** if `ledger/claims.jsonl` exists,  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/conflicts.py" --claims <repo>/ledger/claims.jsonl --out <repo>/ledger/conflict-candidates.jsonl`  
   Do **not** pass `--apply` here — candidates stay `confirmed: false` until the finder accepts them.

4. **Conflicts (agent):** Start `gr-conflict-finder` with the repo, project, claims, and `conflict-candidates.jsonl`.  
   It confirms pairs, writes register rows, and may set `conflicts_with`.

5. **Escalate to Opus:** For every candidate with `escalate: opus` (or finder escalation records), re-invoke a one-shot pass with model `claude-opus-5-5` on that pair only (still must not reconcile — only clarify precedence or mark Unconfirmed). Record escalations under `ledger/conflict-escalations.jsonl`.

6. Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/readiness.py" --repo <repo> [--project <slug>]` and show the 12-item table.

7. Report gap counts by priority, candidate count, confirmed conflicts, escalations, and readiness item 6 blocks.
