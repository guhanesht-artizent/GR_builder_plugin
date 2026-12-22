# Phase 0: Contracts

**Model:** claude-opus-5-5 · **Reads:** SPEC.md §2–§6, `../sample_golden_repo/shared/schemas/`, `../sample_golden_repo/repo-manifest.yaml`, one project manifest

## Tasks
- [x] T0.1 Plugin skeleton: `.claude-plugin/plugin.json`, empty dirs from SPEC §4, `pyproject.toml` (PyYAML, jsonschema, pytest)
- [x] T0.2 Derive `skills/golden-repo/templates/repo/` from the sample tree (structure + stub files, no client content)
- [x] T0.3 JSON Schemas in `skills/golden-repo/schemas/`: `repo-manifest`, `project-manifest`, `artifact-front-matter`, `input-document`, `input-decision`, `input-answers`, `input-reference`, `source-entry`, `claim`, `gap`, `open-item`, `run-report`
- [x] T0.4 Client input templates in `templates/inputs/` (document, decision, answers, reference), each with a filled example in comments
- [x] T0.5 `references/ids.md` (ID prefixes, formats, regexes) and `references/client-knowledge.md` (client-only field list with ask_role per field)
- [x] T0.6 `scripts/check_sample.py`: validate the sample's manifests and front matter against the schemas; write `REPORT-phase0.md`
- [x] T0.7 Confirm whether a plugin agent definition can preload a named skill; record result in SPEC §11

## Exit criteria
- Sample validates against schemas; every failure in REPORT-phase0.md is a known sample gap, not a schema bug.
- Schemas use the vocabularies in `../sample_golden_repo/shared/controlled-vocabularies/`.

## Prompt
```
Read SPEC.md and tasks/phase-0-contracts.md. Do T0.1–T0.7 in order.
Derive schemas from the sample's actual files (shared/schemas, manifests, front matter) — sample a few files per type, do not read the whole repo.
No model calls in scripts. Tick each task when done. Stop after REPORT-phase0.md.
```
