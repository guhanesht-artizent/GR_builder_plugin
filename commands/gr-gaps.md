---
description: Find what the repo lacks; write the gaps ledger and open items; report readiness.
argument-hint: --repo PATH [--project SLUG]
---

1. Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/gaps.py" --repo <repo> [--project <slug>] --register`. This writes `ledger/gaps.jsonl`
   and adds an `OI-` row for each gap that has none.
2. Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/readiness.py" --repo <repo> [--project <slug>]` and show the 12-item table.
3. Report the gap count by priority, the gaps with no owner role, and every guardrail block that readiness
   item 6 shows. Do not close any open item.
