---
description: Run the eval harness headless across all packages; scripts score against answer keys; judge only for question quality and prose.
argument-hint: [--package NAME] [--skip-judge] [--skip-skills]
---

Headless eval (T5.7). No interactive exploration. Scripts first; model judge only for question quality / prose.

1. **Packages + scorecard (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/evals/score.py" --skills --judge --round-trip --out "${CLAUDE_PLUGIN_ROOT}/evals/scorecards"`  
   Add `--package <name>` when `$ARGUMENTS` names a package. Pass `--judge` unless `--skip-judge` was requested; omit `--skills` when `--skip-skills` was requested.

2. **Round-trip alone (optional re-check):**  
   `python "${CLAUDE_PLUGIN_ROOT}/evals/round_trip.py"`

3. **Judge calibration (script):**  
   `python "${CLAUDE_PLUGIN_ROOT}/evals/judge.py" --model-rotate`  
   Agreement against `evals/calibration/questions.json` (30 human-graded items) must be ≥90% or question-quality scores are dropped.

4. **CI parity (V1–V6 + skill evals):** when this command runs in CI, also:  
   `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/validate.py" <golden-slice> --offline` for each package `golden/` that is a full repo (skip if the slice is too small to validate), and  
   `python "${CLAUDE_PLUGIN_ROOT}/evals/run_skills.py"`.

5. Report the scorecard path (`evals/scorecards/scorecard.md`). Exit non-zero if any **blocking** threshold fails (SPEC §9). Warn metrics do not fail the command unless the caller asks.
