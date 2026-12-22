# Phase 2: Gaps, readiness and questionnaires

**Model:** claude-sonnet-5-5 · **Reads:** SPEC.md §5, §6, §7, §8; `references/client-knowledge.md`

## Tasks
- [ ] T2.1 `scripts/trace.py` (V4): epic→story→use case→UAT; requirement→AC/UAT or OI; control→evidence or OI; decision `affects` resolve
- [ ] T2.2 `scripts/gaps.py`: compare repo vs template required content + client-knowledge list → `ledger/gaps.jsonl` and open-items register; documents referenced but not provided → OI
- [ ] T2.3 `scripts/readiness.py`: 12-item checklist from the guide, met/partly/not met with evidence
- [ ] T2.4 `agents/gr-questionnaire-writer.md` (Haiku): gaps → one `answers` pack per role; ≤25 words per question; reason + seen options; skip gaps a source answers
- [ ] T2.5 `scripts/answers_intake.py`: lint answers packs, register as sources, map `## Q-…` to open items
- [ ] T2.6 `agents/gr-decision-explorer.md` + `skills/gr-explore-decisions/SKILL.md`: decision notes → decision records
- [ ] T2.7 Commands: `gr-init`, `gr-intake`, `gr-gaps`, `gr-questionnaire`, `gr-answers`, `gr-readiness`, `gr-decisions`
- [ ] T2.8 Tests against the sample's open-items register as expected output

## Exit criteria
- On the sample, gaps.py finds its documented open items (recall ≥95%).
- Generated question packs are answerable by a Product Owner (spot-check 10).

## Prompt
```
Read SPEC.md and tasks/phase-2-gaps.md. Do T2.1–T2.8.
Scripts stay deterministic; only T2.4 and T2.6 are agent/skill files (Markdown prompts, no Python model calls).
Expected outputs come from ../sample_golden_repo/projects/relationship-intelligence-v1 open-items register.
Run pytest; tick tasks.
```
