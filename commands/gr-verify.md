---
description: Run V1–V7 verification and draft a review packet (MR description). Readiness is reported, not gated.
argument-hint: --repo PATH [--project SLUG] [--offline]
---

1. **V1 V2 V3 V5 V6 (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/validate.py" <repo> --offline`  
   (drop `--offline` only when the caller asked for live repo checks).

2. **V4 (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/trace.py" --repo <repo> [--project <slug>]`

3. **V7 ledger claims (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/v7_claims.py" --repo <repo> --apply --out <repo>/ledger/v7-claims.json`

4. **V7 synthesis (agent):** Start `gr-verifier` on the synthesis Markdown the writer produced. Save JSON under `ledger/v7-grounding.json`.

5. **V7 merge (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/v7_merge.py" --repo <repo> --verdicts <repo>/ledger/v7-grounding.json`  
   Merges verifier ledger verdicts into `claims.jsonl` and recomputes the 2% unsupported rate (exit non-zero on block).

6. **Readiness (report only):**  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/readiness.py" --repo <repo> [--project <slug>]`

7. **Review packet:** Write a short MR description with V1–V7 status, ledger verdict counts, unsupported rate, open conflicts, readiness summary. Tool never approves.

8. Exit non-zero if V1–V6 blocked, V4 blocked, or V7 merge `verdict` is `block`.
