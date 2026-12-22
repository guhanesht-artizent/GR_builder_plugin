---
description: Turn decision notes into decision records, then check their links.
argument-hint: --repo PATH [--project SLUG]
---

1. For each decision input in the register that has no record in `decisions/`, start the
   `gr-decision-explorer` agent with that input's `SRC-` id. Run them one at a time.
2. Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/trace.py" --repo <repo> --project <slug>`. Fix nothing in the records yourself. Report
   every `dangling-link` block with its file and line.
3. Report the records written, each `decision_status`, and every `TBD`.
