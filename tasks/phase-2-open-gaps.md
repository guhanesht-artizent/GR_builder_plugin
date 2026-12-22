# Open gaps from phase 2 (to finish later)

**Model:** claude-sonnet-5-5 (explorer runs); Opus for the phase 2 review · **Reads:** SPEC.md §9, §10; `phase-2-gaps.md`; `phase-3-explorers.md`

Carried over from phase 2. Phase 2 tasks T2.1–T2.8 are done; these are what stayed open.

## Tasks
- [ ] G1 Get approval, then run `gr-document-explorer` over the sample's 227 heading slices in 40 project documents (`ledger/explorer/*.json`), then `gaps.py --register`.
- [ ] G2 Measure gap recall against the open-items register (baseline: 7 of 54, 13%) and precision of the new gaps. Target from SPEC §9: recall ≥95%. Report the number even if it misses.
- [ ] G3 Hand-label about 30 register-style items as a calibration set, so recall is not measured only against the register (which is partly circular).
- [ ] G4 Question-pack answerability: a Product Owner spot-checks 10 questions from `questionnaires/` (phase 2 exit criterion, not run).
- [ ] G5 Fix the V6 person-name false positive: "Engineering Leader" in `approver_roles` of `adr-009` is blocked. This also makes readiness item 6 "not met". Add a test with the role.
- [ ] G6 Phase 3 pieces the explorers depend on: `gr-claims` skill (T3.1), `slice.py` and `ledger.py` (T3.3), eval harness (T3.7).
- [ ] G7 Remove the `ledger/` the sample may still hold from earlier runs; confirm `sample_golden_repo` is clean in git (`git status`).

## Exit criteria
- Recall ≥95% on the register, or a documented reason for the miss and an agreed new target.
- Precision of explorer gaps reported with the recall number.
- Question-pack spot-check recorded.
- `pytest` green, including the V6 regression test.
