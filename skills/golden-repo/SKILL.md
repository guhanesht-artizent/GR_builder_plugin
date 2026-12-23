---
name: golden-repo
description: Orchestration skill for the golden-repo-builder plugin — workflow, non-negotiable rules, command→agent map, and pointers to schemas/scripts/templates.
---

# golden-repo

Use this skill when scaffolding, intaking, exploring, synthesizing, or verifying a client's golden repo.

## Non-negotiable rules (SPEC §2)

1. **Originals are never edited.** Inputs are stored byte-for-byte with SHA-256.
2. **No invented client facts.** Client-only fields stay `TBD` with an open item (`OI-`) and an accountable role.
3. **Never reconcile silently.** Disagreements go to the conflicts register, unresolved, with stated precedence and an owner role.
4. **Everything the tool writes is `draft`.** Never set `status: approved`.
5. **Code does not overrule a client decision.** Record contradictions and ask.
6. **Roles, not names.** No person names, secrets, credentials, PAN, or account numbers in output.
7. **Scripts first.** Anything checkable deterministically is a script; models only extract, synthesize, and judge.

## Workflow (commands)

1. `/gr-init` → scaffold  
2. `/gr-intake` → lint, hash, store, register  
3. `/gr-explore` → slice → explorers → `ledger.py` claims/gaps  
4. `/gr-decisions` → decision records  
5. `/gr-code` → pin, inventories, code explorers  
6. `/gr-synthesize` → writer drafts connecting artifacts from claims  
7. `/gr-gaps` → gaps script, conflict candidates (no auto-apply), conflict finder, Opus escalate, readiness  
8. `/gr-questionnaire` → role answer packs  
9. `/gr-answers` → intake + answer explorer + closures (project-scoped)  
10. `/gr-verify` → V1–V6, `v7_claims.py`, verifier agent, `v7_merge.py`, review packet  
11. `/gr-refresh` → re-verify affected claims  
12. `/gr-eval` → headless package scorecard (`evals/score.py`); judge only for question quality/prose

## Agent map

| Agent | Skill(s) | Role |
|---|---|---|
| gr-document-explorer | gr-claims, gr-explore-documents | one document slice → claims/gaps JSON |
| gr-decision-explorer | gr-claims, gr-explore-decisions | decision note → decision-claims |
| gr-answer-explorer | gr-claims, gr-explore-answers | one Q- → claims/closures/gaps |
| gr-reference-explorer | gr-claims, gr-explore-references | reference snapshot slice → claims |
| gr-code-explorer | gr-claims, gr-explore-code | inventories → product context + code_verdicts |
| gr-conflict-finder | gr-claims | pairwise conflicts; escalate ambiguous to Opus |
| gr-writer | gr-claims, golden-repo | synthesis from ledger only; draft; cite CLM ids |
| gr-verifier | gr-claims | V7 synthesis sentences; 2% unsupported threshold |
| gr-questionnaire-writer | — | short questions per role |

## Scripts (under `scripts/`)

`scaffold` · `intake` · `lint_inputs` · `pin` · `slice` · `ledger` · `gaps` · `conflicts` · `v7_claims` · `trace` · `readiness` · `validate` · `guardrails` · `answers_intake` · `claims_vs_code` · `adapters/run`


## Schemas and templates

JSON Schema files live in `schemas/`. Repo skeletons and input stubs live in `templates/`. ID scheme and client-only fields: `references/ids.md`, `references/client-knowledge.md`.

## Writer notes

- Fill artifact `sources:` from the claim citations used in the draft (`SRC-` paths), not invented paths.
- Legal banner on `artifact_type: regulatory-matrix` or `regulatory-assessment` (and paths under regulatory):  
  `> must be reviewed by Legal before it is relied on`
