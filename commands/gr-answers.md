---
description: Register client answers packs, map to open items, then explore answers and apply closures.
argument-hint: --repo PATH [--project SLUG] ANSWERS.md...
---

1. Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/answers_intake.py" $ARGUMENTS`. It lints and registers each pack, then writes `ledger/answers-map.jsonl`.

2. Report every rejected pack with its lint messages, and every question with no answer.

3. **Explore answers:** For each answered `## Q-` in the registered packs, start `gr-answer-explorer` with the slice text and the linked open-item / gap ids from `answers-map.jsonl`. Write JSON to `ledger/explorer/answers-<Q-id>.json`.

4. **Merge + closures:**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/ledger.py" --in <repo>/ledger/explorer --out <repo>/ledger/claims.jsonl --existing <repo>/ledger/claims.jsonl --closures-out <repo>/ledger/closures.jsonl --apply-closures --repo <repo> --project <slug>`  
   (`--project` is required for closures — OI ids are per-project.)

5. Do not invent closures for questions the explorer did not see.
