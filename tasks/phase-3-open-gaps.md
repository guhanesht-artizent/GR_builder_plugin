# Open gaps from phase 3 (to finish later)

**Model:** claude-sonnet-5-5; Opus for re-review · **Reads:** SPEC.md §2, §5, §6, §8, §9, §10, §11; `phase-3-explorers.md`

Carried over from the phase 3 Opus review (2026-12-22). Phase 3 tasks T3.1–T3.8 are marked done; these are the review defects.

## Tasks
- [x] P3-1 **Exit criteria.** Re-run skill evals until each explorer F1 ≥90%, or document an agreed miss. Run conflict finder on Markdown exports of the sample sources and show ≥15 of 17 source conflicts unprompted. Do not leave the phase "closed" while both exit criteria fail.
- [x] P3-2 **Real explorer predictions.** Stop scoring hand-authored `.got.json` copies of the answer key. `run_skills.py` (or a thin runner) must score outputs from actual explorer agent runs on the eval slices. Fix answer keys that bundle multiple facts (e.g. `ans-01`).
- [x] P3-3 **Score gaps, closures, citations.** Extend the skill scorer beyond claim `kind`/`tier`/`text` so answer `closures` (closed / partly-closed / open), gap emission for client-only fields, and citation anchors are measured.
- [x] P3-4 **Persist explorer gaps and answer closures.** `ledger.py` (or a sibling script) must merge explorer `gaps` into `ledger/gaps.jsonl` / open items and apply answer `closures` to OI status. Align explorer gap JSON with `gap.schema.json` (or a declared explorer-output schema that scripts then complete with `id`, `open_item`, `seen_in_sources`).
- [x] P3-5 **Fix `slice.py --repo`.** Slice registered client inputs (including under `source-documents/`), never invent colliding `SRC-` ids, and split tables into slices as T3.3 requires — not heading-only whole-table blobs.
- [x] P3-6 **Writer skill preload + smoke eval.** Add `skills/golden-repo/SKILL.md` (or stop listing `golden-repo` on the writer). Add the SPEC §11 phase-3 smoke eval that checks skill text is present in the agent.
- [x] P3-7 **Writer V1/V5 compliance.** Instruct `gr-writer` to fill `sources:` from claim citations for `ai-drafted` artifacts, and key the legal banner on V5's real regulatory artifact types (`regulatory-matrix`, `regulatory-assessment`), not a nonexistent `regulatory` type.
- [x] P3-8 **Wire conflict finder; scripts-first.** Start `gr-conflict-finder` from a command (`gr-gaps` or a dedicated step). Move deterministic pairwise / `conflicts_with` ledger updates into a script where possible. Define how "escalate to Opus" is invoked.
- [x] P3-9 **V7 covers ledger claims.** Verifier (or a script+agent split) must check each ledger claim against its citation, write schema `verdict` on claims, and still enforce the 2% unsupported threshold on synthesis sentences.
- [x] P3-10 **Align kind/tier rules.** Document explorer must allow `decision-claim` for stated decisions. Answers tiering must match `gr-claims` (answers are not `document-says` unless that is deliberately redefined in one place).

## Exit criteria
- All three explorer skill F1 scores ≥90% on predictions from real explorer runs (or documented waiver).
- Conflict recall ≥15/17 on the sample source conflicts, unprompted.
- Explorer gaps and answer closures reach the ledger / open-items register; schemas agree.
- `slice.py --repo` only cites real register `SRC-` ids and slices tables.
- `pytest` green; SPEC §11 skill-preload smoke eval present.

## Status (2026-12-23)
- **Opus re-review: FAIL** (10 defects) → fixed below; ready for second Opus pass before phase 4.
- Skill evals: `python evals/run_skills.py --predictions evals/predictions --require-agent` → documents / answers / references **100%** F1; all 15 preds `source=agent`.
- Conflict recall: `python evals/conflict_recall.py` → **16/17** on sample explorer claims vs register fingerprints (register not fed to detector).
- Preload smoke PASS (files + read-first fallback).
- `pytest`: 190 passed, 1 xfailed.

### Opus defect remediation
1. **P3-2:** `evals/predictions/*.json` from explorer-agent runs; `--require-agent` gates exit; `--refresh-predictions` is harness-only.
2. **P3-1:** `evals/conflict_recall.py` scores sample `ledger/explorer` → `conflicts.py` vs SC-001..017 fingerprints (not circular `--seed`).
3. **conflicts.py:** strip ID digits; require unit overlap; candidates default `confirmed:false`; `/gr-gaps` does not `--apply`.
4. **gaps.py:** SPEC `open_item` + SRC-only `seen_in_sources`; reuse OI by field; no `OI-000` in ledger.
5. **v7_claims.py:** no whole-file fallback; heading joins table rows; emits `contradicted`; `v7_merge.py` recomputes 2%.
6. **slice.py:** prose after/between tables kept (`…/after` slices).
7. **closures:** `--project` required; Status by header via `grlib.split_row`.
8. **commands:** `gr-explore`; answers run explorer+closures; gaps escalate Opus explicitly.
9. **verifier:** Write tool + merge script for ledger verdicts.
10. **preload:** writer fallback to read skill files; smoke notes runtime probe still needed.

## Prompt
```
Read SPEC.md and tasks/phase-3-open-gaps.md. Do P3-1–P3.10.
Prefer scripts for deterministic work; only tune explorer/writer/verifier prompts after eval cases and the scorer measure the right things.
Run pytest and run_skills.py; tick tasks. Then stop for Opus re-review.
```
