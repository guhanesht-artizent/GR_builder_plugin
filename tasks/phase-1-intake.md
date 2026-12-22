# Phase 1: Intake and deterministic checks

**Model:** claude-sonnet-5-5 (Haiku for fixtures) · **Reads:** SPEC.md §2, §3, §6, §8; `skills/golden-repo/schemas/`

## Tasks
- [ ] T1.1 `scripts/scaffold.py`: create a golden repo from `templates/repo/`; client-only fields `TBD` with generated OIs
- [ ] T1.2 `scripts/lint_inputs.py`: per input type — front matter, required headings, table column consistency, ID column present and unique, `affects`/Q-ID existence. Output `file:line: message`; exit 1 on errors
- [ ] T1.3 `scripts/intake.py`: lint → SHA-256 → copy byte-for-byte to `source-documents/` → append `sources.yaml` (table row counts) → evidence index
- [ ] T1.4 `scripts/pin.py`: record repo full SHA, per-file SHA-256 inventory, reachability; reject short SHAs
- [ ] T1.5 `scripts/validate.py` with V1, V2, V3, V5, V6 (one module per layer); exit non-zero on block; JSON + text report
- [ ] T1.6 `hooks/hooks.json` + guard script: block writes containing secrets/PAN/person names, and any write to a registered original
- [ ] T1.7 Fixtures (Haiku): `tests/fixtures/` with good and malformed inputs for each type (duplicate ID, ragged row, missing front matter, unknown `affects`)
- [ ] T1.8 pytest for every script; run V2 against `../sample_golden_repo`

## Exit criteria
- All tests pass; lint accuracy 100% on fixtures.
- V2 on the sample flags unreachable repos, short SHAs and unhashed portal copies.

## Prompt
```
Read SPEC.md and tasks/phase-1-intake.md. Do T1.1–T1.8.
Python 3.11, stdlib + PyYAML + jsonschema only. No model calls.
Write tests alongside each script. Run pytest and show the summary. Tick tasks as done.
```
