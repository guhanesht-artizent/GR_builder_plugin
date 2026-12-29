# Design plan: client-specific GR structure with a standard skeleton

Status: proposal, 29 Dec 2026. Scope: golden-repo-builder plugin.

## 1. Problem

The plugin builds every golden repository (GR) from one fixed tree, `skills/golden-repo/templates/repo/`.
That tree came from the acme-lending baseline: a regulated lender with a control plane, regulatory
matrices, risk appetite, an agent registry and nine numbered project folders.

For a client that does not need that shape, the tree becomes an empty scaffold:

- **Brycer pilot:** 76 of the 88 GR pages outside the source copies are still `provenance: stub`.
- **Brycer's own GR (Golden Repository – BRYCER, v0.6)** uses a different, much smaller layout: four folders,
  one file per module in each, and its own ID scheme (FEAT, WF, BR, API, FE, DEC, GAP). The plugin cannot
  express that layout, so it copied Brycer's files into `source-documents/` and built the acme tree around them.
- **Empty pages produce questions:** each empty stub was a gap, and each gap became a client question
  (fixed partly in `fix/questionnaire-quality`, which now routes template stubs to the delivery team).

## 2. Where the structure is hard-coded today

| Place | What it assumes | Effect |
|---|---|---|
| `validators/v1_structure.py` `check_tree` | Every file in `templates/repo/` must exist | **Blocks** any GR that drops a folder; this is the main lock-in |
| `scaffold.py` | Copies the whole template tree | Creates ~120 files, most of them stubs |
| `gaps.py` rule B, `STUB_CONCEPTS` | File stems such as `risk-appetite`, `retention-and-disposal` | Questions follow files, not needs |
| `grlib.py` (L283–352), `pin.py`, `scaffold.py` | `00-governance/open-items-register.md`, `08-evidence-decisions/source-documents`, `09-archive` | Core plugin plumbing tied to project folder names |
| `readiness.py` | `global/00-control-plane/*`, `07-release-operations` | Readiness scored against acme governance files |
| `validators/v5_facts.py` | Fact → fixed file (`retention` → `retention-and-disposal.md`, `kpi-targets` → `business-case-and-outcomes.md`) | Facts can only live in acme files |
| `references/client-knowledge.md` | Client-only fields of a regulated lender | Compliance questions for unregulated clients |
| Agents (`gr-writer`, explorers) | Folder names in prompts | Writer places content in acme folders |

Only a handful of these paths are *plumbing* that the plugin truly needs (source register, open items,
decisions, evidence, archive). The rest is *content layout*, which should belong to the client.

## 3. Goal

1. A client can **take the standard skeleton** (today's tree, unchanged), **take a lighter standard**, or
   **define their own structure**, including one inferred from a GR they already have.
2. Every plugin feature (intake, ledger, gaps, questionnaires, validation, readiness, traceability) works the
   same whichever structure is chosen.
3. Nothing is created empty unless the client asks for it: a page exists when it has content or a decided owner.
4. The acme sample and its evals keep passing without changes.

## 4. Design

### 4.1 Separate plumbing from content

Split the GR into two areas:

- **Plugin control area** (fixed, the same for every client): `sources.yaml`, `ledger/`, `questionnaires/`,
  the open-items register, the decision log, the source-document store, the evidence index and the archive.
  The plugin owns these; the client never has to adopt them as "their" documentation.
- **Content area** (client-shaped): the pages people and build agents read.

Default location for the control area stays where it is today for the standard structure (backward
compatible). A custom structure may move it, for example under `.gr/` so the client's tree stays clean.

### 4.2 Structure packs

A **structure pack** is a folder with a `structure.yaml` and optional page templates:

```
skills/golden-repo/structures/
  standard/          # today's templates/repo tree, unchanged (regulated, full governance)
  lean/              # product + project essentials, no control plane, no compliance pages
  <client>/          # generated per client, stored in the client's GR as .gr/structure.yaml
```

`structure.yaml` declares the layout in terms of **slots**: named roles a page plays, which the plugin
code uses instead of paths.

```yaml
id: brycer-module-v1
extends: null                 # or: standard / lean, then override below
id_scheme:                    # prefixes this client's pages use (validated in V2)
  FEAT: Feature
  WF: Workflow
  BR: Implemented business rule
  API: Endpoint contract
  FE: Frontend files and patterns
  DEC: Approved decision for new work
  GAP: Possible defect, mismatch or open question
repeat:
  module: [ahj]               # values come from the GR; one page per module per slot
control:                      # plugin plumbing (defaults shown)
  root: .gr
  open_items: .gr/open-items-register.md
  decision_log: .gr/decision-log.md
  source_documents: .gr/source-documents
  evidence_index: .gr/evidence-index.md
  archive: .gr/archive
slots:
  overview:          {path: README.md, required: true}
  feature-pages:     {path: "business/{module}.md", required: true, kinds: [requirement-claim]}
  workflows:         {path: "business/workflows-{module}.md", kinds: [requirement-claim]}
  business-rules:    {path: "business/business-rule-{module}.md", kinds: [rule-claim]}
  api-contracts:     {path: "architecture/api-{module}.md", kinds: [system-claim]}
  frontend:          {path: "architecture/frontend-{module}.md", kinds: [system-claim]}
  data-dictionary:   {path: "data-ai/data-dictionary-{module}.md", kinds: [data-claim, term-claim]}
  test-and-security: {path: "quality-security/testing-and-security-{module}.md", kinds: [control-claim, nfr-claim]}
  # facts the plugin knows how to ask for; absent slot = not asked
  kpi-targets:       {path: "business/{module}.md#kpis", fact: kpi-targets}
  coding-standards:  {path: README.md#generation-guardrails, need: coding-standards}
create: on-content            # on-content | stub (stub = today's behaviour)
```

Key rules:

- **Slots, not paths, in code.** A new `grlib.slot(repo, name, **vars)` resolves a slot to its path(s).
  `gaps.py`, `v5_facts.py`, `readiness.py`, `pin.py`, `scaffold.py` and the writer agent all call it.
- **`required: true`** is the only thing V1 enforces. Optional slots are created when content arrives.
- **`kinds`** tells the writer where each claim kind goes, so placement follows the client's layout.
- **`fact` and `need`** link the client-only fields (client-knowledge.md) and the consumer needs (rule G) to
  a page. A fact with no slot is either asked into the open-items register or, if the profile says it does
  not apply (for example `regulated: false`), not asked at all.
- **`extends`** lets a client start from `standard` or `lean` and drop, rename or add slots instead of
  writing everything.
- **Anchors (`#kpis`)** let a fact live in a section of a page, matching how real client GRs work.

### 4.3 Three ways to choose a structure in `/gr-init`

| Option | Who it suits | What happens |
|---|---|---|
| **Standard** | Regulated clients, or clients with no documentation habit | `structure: standard`; today's tree, today's behaviour |
| **Lean** | Unregulated product teams | `structure: lean`; about 15 pages, no control plane or compliance pages, compliance asked once via `regulated` |
| **Bring your own** | Clients with an existing GR or doc convention (Brycer) | `gr-structure infer --from <dir>` proposes a `structure.yaml` from the client's folders, file patterns and README "Organization" table; a person reviews and accepts it |

The choice and its reason are recorded as a decision (`DEC`) so later changes are traceable.
`gr-profile.yaml` from `fix/questionnaire-quality` gains `structure: <id>`.

### 4.4 Inference for "bring your own"

`gr-structure infer` (deterministic, no model calls):

1. Walk the client folder; group files by folder and by name pattern (`api-ahj.md`, `api-premises.md` →
   `architecture/api-{module}.md`, `module ∈ {ahj, premises}`).
2. Read any README table that maps files to purposes (Brycer's "Organization" table) and use it as the
   slot descriptions.
3. Read ID prefixes from headings and tables (`FEAT-`, `BR-`, `GAP-`) into `id_scheme`.
4. Guess `kinds` from the file purpose words (rule, API, data dictionary, workflow); mark guesses with
   `confidence: low` for the reviewer.
5. Write `structure.proposed.yaml`; `/gr-init --structure .gr/structure.yaml` accepts it after review.

### 4.5 Validation and readiness

- **V1** checks only: required slots exist, control-area files exist, every content page sits in a declared
  slot (an undeclared page is a **warn**, not a block, so clients can add pages freely).
- **V2** checks IDs against `id_scheme` instead of the fixed acme prefixes.
- **V5** resolves facts through slots.
- **Readiness** scores slots by their purpose tags (governance, requirements, architecture, quality) instead
  of named acme files. A structure without governance slots is scored "not applicable" there, not "not ready".

### 4.6 Moving between structures

`gr-structure migrate --to <id>` moves pages by slot name, rewrites links, and lists content that has no
target slot (kept in `.gr/unplaced/`, never deleted). This lets a client start lean and move to standard later.

## 5. What it means for Brycer

- Use **bring your own**, inferred from Golden Repository – BRYCER v0.6 (the structure in 4.2 is close to
  what inference would produce).
- Brycer's v0.6 pages become the content area as they are, instead of being copied into `source-documents/`.
  The other six modules from GR_REFERENCE are added as `module` values when they are rewritten in v0.6 format.
- The plugin's registers move to `.gr/`, so Brycer's tree looks like their own repository.
- Expected effect: the 76 stub pages disappear; questions come only from real gaps, client-only facts that
  apply, and consumer needs.

## 6. Plan

| Phase | Work | Size | Exit check |
|---|---|---|---|
| 1. Slot layer | `structures/standard/structure.yaml` describing today's tree exactly; `grlib.slot()`; replace hard-coded paths in grlib, gaps, pin, scaffold, readiness, v5 | M | All 219 tests and acme evals pass unchanged |
| 2. Structure-aware validation | V1 reads `required`; V2 reads `id_scheme`; undeclared pages warn | S | Standard GR: same findings as today; trimmed GR: no missing-file blocks |
| 3. Lazy creation | `create: on-content`; scaffold makes only required slots and the control area; gaps rule B only for required slots | S | Lean scaffold has 0 stub pages |
| 4. Lean pack | `structures/lean/` plus a lean client-knowledge table driven by `regulated` | S | Lean sample builds and validates |
| 5. Bring your own | `gr-structure infer`, `/gr-init --structure`, `extends` and overrides | M | Inferring from Brycer v0.6 reproduces its 4 folders × module pattern |
| 6. Writer placement | Writer and explorers place claims by `kinds`; prompts stop naming acme folders | M | Brycer pilot rebuilt into its own layout; questionnaire still ≤ 40 |
| 7. Migration | `gr-structure migrate`; docs; README | S | Lean → standard round trip loses no content |

Phases 1–3 are the foundation and change no behaviour for existing GRs. Phases 4–6 deliver the choice.

## 7. Risks and open decisions

- **Traceability across clients.** Evals and readiness compare GRs against one shape. With slots, compare
  by slot purpose. *Decision needed:* is cross-client comparison a goal?
- **Too much freedom.** A custom structure could omit what build agents need. Mitigation: the consumer-need
  rule (G) is structure-independent and still asks for target repo, coding standards, MR rules and tests.
- **Where the control area lives.** Keeping it inside the GR is simplest; a separate `.gr/` folder keeps the
  client tree clean. *Decision needed:* default `.gr/` for custom structures only (recommended), or for all?
- **Who approves a structure.** Recommended: the Golden Repo Steward accepts `structure.proposed.yaml`,
  recorded as a decision.
- **Stub pages as a checklist.** Some teams like empty pages as a to-do list. `create: stub` keeps that
  behaviour on request.

## 8. Recommendation

Build phases 1–3 first: they remove the lock-in (V1 blocking on missing template files) and the empty-page
noise without changing any output for current GRs. Then build bring-your-own (phase 5) with Brycer as the
first client, because Brycer already has a structure the team likes and the plugin is currently overriding it.
