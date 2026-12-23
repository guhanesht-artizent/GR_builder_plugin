# Phase 5: Eval harness

**Model:** claude-opus-5-5 for answer keys, claude-haiku-5-5 for package content, Sonnet for scorer · **Reads:** SPEC.md §9

## Tasks
- [x] T5.1 (Opus) `evals/packages/acme-lending/answer-key.yaml`: conflicts (≥3), stale questions, missing sources, client-only fields, code claims (verified + contradicted), dangling traceability, leakage plants, malformed inputs
- [x] T5.2 (Haiku) Generate the package's Markdown inputs (BRD, epics, personas, stories+UAT, 2 decisions, 1 reference) and a small fixture repo matching the key. Do not edit the key
- [x] T5.3 Second package with a different domain (Opus key, Haiku content)
- [x] T5.4 `evals/score.py`: metrics from SPEC §9 against answer keys; scorecard JSON + Markdown
- [x] T5.5 Round-trip test: run round 1 → scripted answers → round 2; check closure and no unsourced facts
- [x] T5.6 Model judge for question quality: rotate Opus/Fable; calibration set of 30 human-graded items; drop if agreement <90%
- [x] T5.7 Command `gr-eval` (headless, all packages); CI job running V1–V6 + skill evals

## Exit criteria
- [x] Baseline scorecard produced; all blocking thresholds met.

Baseline: `evals/scorecards/scorecard.md` (2026-12-23) — overall blocking PASS; judge calibration 96.7%.

## Prompt
```
Read SPEC.md and tasks/phase-5-evals.md. Do T5.4–T5.7 (keys and packages already exist from T5.1–T5.3).
Score with scripts; use the judge only for question quality and prose. Show the scorecard. Tick tasks.
```
