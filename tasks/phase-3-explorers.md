# Phase 3: Explorers, conflicts, synthesis, grounding

**Model:** claude-sonnet-5-5, Opus review at end · **Reads:** SPEC.md §2, §5, §6, §8, §10

## Tasks
- [x] T3.1 `skills/gr-claims/SKILL.md`: claim/citation format, tiers, no invented facts, record conflicts unresolved, raise gaps with role
- [x] T3.2 Explorer skills + agents: documents, answers, references (decisions done in phase 2). Each takes ONE slice, returns JSON per `claim.schema.json`
- [x] T3.3 `scripts/slice.py`: split inputs by heading/table into slices; `scripts/ledger.py`: merge, dedupe, assign CLM ids
- [x] T3.4 `agents/gr-conflict-finder.md`: pairwise conflicts → conflicts register (precedence stated by sources, owner role); escalate ambiguous to Opus
- [x] T3.5 `agents/gr-writer.md`: artifacts from ledger only, every factual sentence ends `[CLM-id]`, status draft, legal banner on regulatory
- [x] T3.6 `agents/gr-verifier.md` (Opus, V7): refute each sentence against its citation; JSON verdicts; threshold 2%
- [x] T3.7 `evals/skills/<skill>/`: 5 cases each (slice → expected claims) + `evals/run_skills.py` scorer (precision/recall on claims)
- [x] T3.8 Commands `gr-synthesize`, `gr-verify` (V1–V7 + review packet)

**Baseline skill scores (2026-12-22, before any prompt tuning):** sibling `.got.json` first-pass predictions vs expected — documents F1 88.9%, answers 66.7%, references 82.3% (threshold 90%). Prompts not changed after scoring. Opus review defects → [phase-3-open-gaps.md](phase-3-open-gaps.md).

## Agent prompt rules
Explorer: JSON only; one claim per fact; anchor every claim; client-only facts become gaps, never values; link table rows by ID.
Writer: no fact without a claim id; conflicts by id, never resolved in prose; TBD + OI for missing.
Verifier: different model from writer; supported:false if anchor lacks the fact or sentence has no claim id; no style feedback.

## Exit criteria
- Skill eval scores ≥90% each.
- On Markdown exports of the sample's sources, finds ≥15 of its 17 source conflicts unprompted.

## Prompt
```
Read SPEC.md and tasks/phase-3-explorers.md. Do T3.1–T3.8.
Write eval cases (T3.7) before tuning any skill. Run run_skills.py and report per-skill scores before changing prompts.
Tick tasks. Then stop for the Opus review.
```
