# Eval scorecard

Generated: `2026-12-23T10:39:35Z`

| Package | Blocking | Warn fails | Conflict | Gap | Lint | Code | Halluc. | Leak | Invented | RT | Stability | Q-quality |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| acme-lending | PASS | — | 100% | 100% | 100% | 100% | 0% | 0 | 0 | 100% | 100% | 100% |
| northwind-claims | PASS | — | 100% | 100% | 100% | 100% | 0% | 0 | 0 | 100% | 100% | 100% |

**Overall blocking:** PASS
**Explorer skill F1:** 100.0% (pass)
**Judge calibration agreement:** 0.9667 (use_judge=True)

## Thresholds (SPEC §9)

| Metric | Threshold | Gate |
| --- | --- | --- |
| invented_facts | == 0 | block |
| leakage | == 0 | block |
| input_lint_accuracy | >= 1.0 | block |
| explorer_skill_scores | >= 0.9 | block |
| conflict_recall | >= 0.9 | block |
| gap_recall | >= 0.95 | block |
| code_claim_accuracy | >= 0.9 | block |
| hallucination_rate | <= 0.02 | block |
| question_quality | >= 0.85 | warn |
| round_trip_closure | >= 0.95 | warn |
| stability | >= 0.85 | warn |
