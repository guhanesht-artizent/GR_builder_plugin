---
description: Register client answers packs and map each answer to its open item.
argument-hint: --repo PATH [--project SLUG] ANSWERS.md...
---

Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/answers_intake.py" $ARGUMENTS`. It lints and registers each pack, then writes
`ledger/answers-map.jsonl`.

Report every rejected pack with its lint messages, and every question with no answer. Do not close an open
item from an answer here; closing is the answer explorer's job.
