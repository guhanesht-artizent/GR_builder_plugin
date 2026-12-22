# Open gaps from phase 2 (to finish later)

**Model:** claude-sonnet-5-5 (explorer runs); Opus for the phase 2 review · **Reads:** SPEC.md §9, §10; `phase-2-gaps.md`; `phase-3-explorers.md`

Carried over from phase 2. Phase 2 tasks T2.1–T2.8 are done; these are what stayed open.

## Tasks
- [x] G1 Ran `gr-document-explorer` over 215 heading slices in 92 project documents (slices containing open-question markers; 11 batches of ≤20), output in `sample_golden_repo/ledger/explorer/batch-01..11.json` (884 claims, 437 gaps, 0 malformed). `gaps.py --register` NOT run: it would add ~220 OI rows to the sample register; decide later.
- [x] G2 Recall measured (2026-12-22): **50 of 54 open register items = 92.6%** (baseline 13%). Target ≥95% **not met**. Missed: OI-002 (role mailboxes), OI-009 (baseline version label), OI-012 (repo branch controls), OI-016 (effective_date/review_due): metadata and process notes, not prose in a slice. Precision: 214 of 437 explorer gaps name a register OI (26 of those name a non-open/unknown OI); the other 223 are unlabelled and need a human check. Recall is partly circular (slices were selected and gaps matched by `OI-nnn` ids), so treat 92.6% as an upper bound until G3.
- [ ] G3 (deferred to a later phase) Hand-label about 30 register-style items as a calibration set, so recall is not measured only against the register (which is partly circular).
- [ ] G4 (deferred) Question-pack answerability: a Product Owner spot-checks 10 questions from `questionnaires/` (phase 2 exit criterion, not run; needs a human).
- [x] G5 Fix the V6 person-name false positive: "Engineering Leader" in `approver_roles` of `adr-009` is blocked. This also makes readiness item 6 "not met". Add a test with the role.
- [x] G6 Phase 3 pieces the explorers depend on: `gr-claims` skill (T3.1), `slice.py` and `ledger.py` (T3.3) done; eval harness (T3.7) moves to phase 3.
- [x] G7 Sample had no `ledger/` before the G1 run (not a git repo here, so `git status` N/A). It now holds `ledger/explorer/` and `ledger/gaps.jsonl` from G1/G2, which are intended outputs.

## Exit criteria
- Recall ≥95% on the register, or a documented reason for the miss and an agreed new target.
- Precision of explorer gaps reported with the recall number.
- Question-pack spot-check recorded.
- `pytest` green, including the V6 regression test.

**Status (2026-12-22):** G1, G2, G5, G6, G7 done; G3, G4 deferred. Recall 92.6% vs 95% target: documented reason above; proposed new target: ≥95% after the phase 3 conflict/explorer work and a G3 calibration set. pytest: 162 passed, 1 xfailed (the recall test stays xfail, strict).
