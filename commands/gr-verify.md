---
description: Run V1–V7 verification and draft a review packet (MR description). Readiness is reported, not gated.
argument-hint: --repo PATH [--project SLUG] [--offline]
---

1. **V1 V2 V3 V5 V6 (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/validate.py" <repo> --offline`  
   (drop `--offline` only when the caller asked for live repo checks).

2. **V4 (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/trace.py" --repo <repo> [--project <slug>]`

3. **V7 (agent):** Start `gr-verifier` on the synthesis Markdown the writer produced (and any other draft artifacts the caller names). Save its JSON verdicts under `ledger/v7-grounding.json`.

4. **Readiness (report only):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/readiness.py" --repo <repo> [--project <slug>]`

5. **Review packet:** Write a short MR description to stdout (and optionally `ledger/review-packet.md`) with:
   - layer table: V1–V7 status (pass / warn / block) and counts
   - unsupported rate from V7 vs 2% threshold
   - open conflicts (`C-` / `SC-`) and high-priority open items
   - readiness score summary
   - explicit note: readiness is reported, not gated; the tool never approves

6. Exit non-zero in your reply if any of V1–V6 blocked, V4 blocked, or V7 `verdict` is `block`. Do not edit originals or set `approved`.
