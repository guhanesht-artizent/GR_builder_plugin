# Golden Repo Builder: specification

Condensed from the design artifact "Golden repo builder plugin" (draft v3). Build sessions read this file, not the artifact.

## 1. Purpose

A Claude Code plugin that helps a delivery team assemble, verify and maintain a client's **golden repo**: a governed Git repo of controlled artifacts (governance, requirements, design, evidence, decisions) traceable to client sources.

Most content comes from the client (documents, decisions, answers). Code is one input, used to describe systems as built and to check what documents claim.

Reference sample: `../sample_golden_repo/` (GR-DL-001; `global/`, `shared/`, `products/`, `projects/relationship-intelligence-v1/`). Pilot code: `../tce-csharp`, `../pwa`, `../tce-react`.

## 2. Non-negotiable rules

1. **Originals are never edited.** Each input is stored byte-for-byte with a SHA-256.
2. **No invented client facts.** Client-only fields stay `TBD` with an open item (`OI-`) and an accountable role.
3. **Never reconcile silently.** Disagreements between sources go to the conflicts register, unresolved, with stated precedence and an owner role.
4. **Everything the tool writes is `draft`** and cites its sources. The tool never sets `status: approved`.
5. **Code does not overrule a client decision.** Contradictions are recorded and asked about.
6. **Roles, not names.** No person names, secrets, credentials, account numbers or cardholder data in output.
7. **Scripts first.** Anything checkable deterministically is a script; models only do extraction, synthesis and judgment.

## 3. Inputs

Every input except code is a Markdown file in one of four types. Clients export Word/Excel themselves and sign off the export. Clients never edit `sources.yaml`.

| Type | Required front matter | Body convention |
|---|---|---|
| `document` | `source_type, title, provided_by_role, date, classification, supersedes` | Headings for structure; tables have an ID column, one table per heading |
| `decision` | `source_type, date, decided_by_role, decision_status, affects[], classification` | Decision, Context, Rejected sections. Unconfirmed → `decision_status: Open` |
| `answers` | `source_type, pack, answered_by_role, date` | One `## Q-XXX-NN` heading per question |
| `reference` | `source_type, url, retrieved, pinnable: false` | Snapshot of what was read; its hash is the citation target |

Code repos: full 40-char commit SHA plus a per-file SHA-256 for every cited file. Short SHAs are rejected. An unreachable repo is an open item.

Client-only fields (must never be filled without a client source): customer, risk_tier, deployment_profile, owners per role, authoritative systems, regulatory scope, KPI targets, retention, risk appetite, security baseline, policy index.

## 4. Plugin layout

```
golden-repo-builder/
├── .claude-plugin/plugin.json
├── skills/
│   ├── golden-repo/              # orchestration: workflow, rules, command→agent map
│   │   ├── SKILL.md
│   │   ├── references/           # ids.md, client-knowledge.md, metadata.md, guide-digest.md
│   │   ├── templates/repo/       # global/, shared/, product, project skeletons + stubs
│   │   ├── templates/inputs/     # document.md decision.md answers.md reference.md
│   │   ├── questionnaires/       # question banks per guide section
│   │   ├── schemas/              # JSON Schema files (see §6)
│   │   └── scripts/              # scaffold intake lint_inputs pin trace gaps readiness validate report; adapters/
│   ├── gr-claims/                # shared claim/citation/tier/conflict/gap rules
│   ├── gr-explore-documents/  gr-explore-decisions/  gr-explore-answers/
│   ├── gr-explore-references/ gr-explore-code/ (references/stacks/*.md)
├── agents/                       # gr-{document,decision,answer,reference,code}-explorer,
│                                 # gr-conflict-finder, gr-questionnaire-writer, gr-writer,
│                                 # gr-verifier, gr-guardrail-auditor
├── commands/                     # gr-init gr-intake gr-decisions gr-code gr-synthesize gr-gaps
│                                 # gr-questionnaire gr-answers gr-verify gr-readiness gr-refresh gr-eval
├── hooks/hooks.json              # write guard: secrets, person names, edits to originals
├── evals/skills/  evals/packages/
└── tests/                        # pytest for scripts
```

Language: Python 3.11; deps PyYAML, jsonschema, pytest only.

## 5. Components

| Piece | Kind | Owns | Never |
|---|---|---|---|
| intake + lint | script | hash, store, lint against type, register, evidence index | edit a source |
| source register | data | `sources.yaml` entries | hold content |
| document explorer | agent | requirements, rules, terms, stated decisions, system claims, anchored | fill gaps |
| decision explorer | agent | decision records (date, role, status, affects) | record unstated decisions |
| answer explorer | agent | map answers → open items; close/partly close/open | guess the mapping |
| reference explorer | agent | claims from dated snapshots | treat as pinned |
| code explorer | agent | product context; verdict per document claim: verified / contradicted / partly / not determinable | overrule decisions |
| conflict finder | agent | conflicts register with precedence and owner | reconcile |
| gaps + readiness | script | open items vs template + 12-item checklist | mark met without evidence |
| questionnaire writer | agent | short questions per role with reason and seen options | ask what a source answers |
| writer | agent | glossary, domain model, rules, NFRs, risk register, traceability, all from ledger claims | add facts not in ledger |
| verifier + validators | agent + script | V1–V7 | approve |

## 6. Data contracts

```yaml
# sources.yaml
- id: SRC-012
  type: document            # document|decision|answers|reference|code-repo
  stored_at: <path>
  sha256: "<64 hex>"
  received: 2026-10-20
  provided_by_role: Product Owner
  classification: confidential
  lint: pass
  tables: [{heading: "User Stories", id_column: "Story ID", rows: 303}]
  supersedes: null
- id: SRC-031
  type: code-repo
  repo: <url>
  commit: "<40 hex>"
  file_hashes: inventories/<repo>.files.sha256
  access: reachable         # reachable|unreachable
```

```json
// ledger/claims.jsonl (one per line)
{"id":"CLM-0412","kind":"requirement-claim","text":"...","tier":"document-says|decision|code-verified|reference",
 "citations":["SRC-009:file.md#Heading"],"conflicts_with":["CLM-0388"],"verdict":"supported|unsupported|contradicted","target":"<artifact path>"}
// ledger/gaps.jsonl
{"id":"GAP-004","field":"project-manifest.risk_tier","why":"...","ask_role":"Security Lead","priority":"H|M|L",
 "seen_in_sources":[],"open_item":"OI-004","question":"Q-SEC-03"}
```

ID prefixes: `SRC- CLM- GAP- OI- Q-<AREA>- C-` (conflict) `DEC- ADR- E- US- UC- UAT-`. Full scheme in `skills/golden-repo/references/ids.md`.

Artifact front matter separates `status` (draft|proposed|approved, golden-repo approval) from `decision_status` (Open|Resolved|Superseded). `provenance`: ai-drafted | converted-from-source | derived-from-code | stub | source-original | authored.

## 7. Workflow (commands)

1. `/gr-init`: topology, client, products, projects, baseline version; scaffold; client fields `TBD` + OI.
2. `/gr-intake`: lint → hash → store → register → evidence index; pin repos; reference snapshots.
3. explore documents (agents, per heading/table slice) → ledger.
4. `/gr-decisions`: decision notes → decision records (linked, not merged).
5. `/gr-code`: pin, adapters → inventories, code explorers → product files + `claims-vs-code.md`.
6. `/gr-synthesize`: writer produces connecting artifacts, cited, draft.
7. `/gr-gaps`: conflicts register, open items, missing sources, readiness score.
8. `/gr-questionnaire`: one `answers` Markdown pack per role.
9. `/gr-answers`: lint, register, explore, close items; repeat from 3 for changed scope.
10. `/gr-verify`: V1–V7 + review packet (MR description). Readiness reported, not gated.
11. `/gr-refresh`: superseded inputs, new decisions, new commits → re-verify affected claims.

## 8. Verification

| Layer | Checks | Kind | Fail |
|---|---|---|---|
| V1 Structure | tree vs template, required files, schemas, unique IDs, vocab, links | script | block |
| V2 Source integrity | hashes match, originals unmodified, `sources:` resolve, full SHA + per-file hash, unreachable → OI, snapshots hashed, superseded archived | script | block |
| V3 Input conformance | front matter, headings, table columns, ID column unique, `affects`/Q-IDs exist, row counts match register | script | block |
| V4 Traceability | no dangling IDs; requirement→AC+UAT or OI; control→evidence or OI | script | block dangling / warn missing |
| V5 No invented facts | client-only fields TBD+OI or cited; stubs stay stubs; no approved without approval log; legal banner on regulatory | script | block |
| V6 Guardrails | secrets, credentials, account IDs, PII/PAN, person names | script | block |
| V7 Grounding | each claim supported by citation; every synthesis sentence has a claim; conflicts not resolved in prose | agent | block above 2% unsupported |

V1–V6 also run as a CI job on the golden repo. `validate.py` exits non-zero on any block.

## 9. Quality thresholds (eval harness)

Blocking: invented facts 0 · leakage 0 · input lint accuracy 100% · explorer skill scores ≥90% · conflict recall ≥90% · gap recall ≥95% · code-claim accuracy ≥90% · hallucination ≤2%.
Warn: question quality ≥85% · round-trip closure ≥95% · stability across 3 runs ≥85%. Cost/time tracked, alert at +25%.

Model judge only for question quality and prose; calibrated on 30 human-graded items, dropped below 90% agreement.

## 10. Model routing

**Runtime (inside the plugin):**
| Role | Model |
|---|---|
| questionnaire writer, claim dedupe, formatting | claude-haiku-5-5 |
| explorers, conflict finder, writer | claude-sonnet-5-5 |
| verifier (V7), escalation of low-confidence/uncited claims (one retry) | claude-opus-5-5 |
| eval judge | rotate claude-opus-5-5 / claude-fable-5-2 |

Static skill text and schemas sit in a cached prefix; explorers receive one heading/table slice each and return JSON only.

**Build (developing the plugin):** Opus for contracts, eval answer keys and end-of-phase review; Sonnet for implementation; Haiku for fixtures, templates, boilerplate; Fable only after two failed Sonnet attempts.

## 11. Open decisions

- ~~Can a plugin agent definition preload a named skill?~~ **Phase 0, confirmed for subagents in general:** agent front matter accepts `skills: [name, ...]`. The full skill content is injected at startup, up to 32 skills; skills with `disable-model-invocation: true` cannot be preloaded; a missing skill is skipped with a debug warning. Source: code.claude.com/docs/en/sub-agents.md. **Not confirmed in the docs:** whether this works for *plugin-provided* agents (`skills` is not on the plugin reference's list of ignored fields, so it probably does), and how to name a plugin skill (probably namespaced, `golden-repo-builder:gr-claims`). Plan: agents declare `skills:`; phase 3 adds a smoke eval that checks the skill text is present. If it fails, fall back to "read the skill first", checked by an eval.
- Client originals inside the golden repo unless client policy forbids (then hash + location only).
- Threshold sign-off: Golden Repo Steward and Quality Lead.
- Approved models per data classification for each client.
