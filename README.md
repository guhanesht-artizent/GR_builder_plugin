# Golden Repo Builder — usage guide

A **Claude Code plugin** that helps a delivery team assemble, verify, and maintain a client's **golden repo** (GR): governed artifacts (governance, requirements, design, evidence, decisions) that stay traceable to client sources.

This README is for **using** the plugin, not building it. Build phases live under [`tasks/`](tasks/). Contracts live in [`SPEC.md`](SPEC.md).

---

## What you get

| You provide | The plugin produces (all `draft`) |
|---|---|
| Client Markdown inputs (docs, decisions, answers, references) | Scaffolded golden-repo tree |
| Optional code repos (full 40-char commit SHAs) | Source register + evidence index |
| Role answers to questionnaires | Claims ledger, gaps, conflicts |
| Checkpoints between stages | Synthesized artifacts + review packet |

**Hard rules (always):** originals are never edited; no invented client facts; conflicts stay open until a human decides; the tool never sets `status: approved`.

---

## Install (Claude Code plugin)

Until marketplace packaging (Phase 7), load the plugin from this folder.

1. Open Claude Code.
2. Add / enable the local plugin rooted at `golden-repo-builder/` (the directory that contains `.claude-plugin/plugin.json`).
3. Confirm slash commands appear: type `/gr` — you should see `/gr-init`, `/gr-intake`, `/gr-explore`, and the rest.
4. Work in a session where that plugin is enabled. Prefer `/clear` between major stages so state lives in files, not chat.

**Requirements:** Python 3.11+, `PyYAML`, `jsonschema`, `pytest` (for evals). Scripts run via Claude under `CLAUDE_PLUGIN_ROOT`.

---

## Two ways to use it

### Mode A — Manual slash commands (you drive each stage)

Best when you want tight control, a pilot, or clear checkpoints.

1. Prepare Markdown inputs (see [Inputs](#inputs-you-must-prepare)).
2. Type each `/gr-*` command in order (see [Command cheat sheet](#command-cheat-sheet)).
3. After every stage, read the report Claude prints (paths written, open items, blocks).
4. When questionnaires appear, **humans** fill answer packs; then you run `/gr-answers`.
5. Finish with `/gr-verify` and review the packet. Humans approve — Claude does not.

### Mode B — Plugin-guided (you describe the goal; Claude proposes stages)

Best when you want Claude to remember the workflow and draft more of the GR for you.

1. Install the plugin (same as above).
2. Give a clear kickoff prompt, for example:

   > Use the golden-repo-builder plugin. Build a golden repo for \<client\> at \<path\>.  
   > Product: \<id:slug:Name\>. Project: \<id:slug:Name:product-slug\>.  
   > Client inputs are in \<folder\>. Code repos: \<paths + full SHAs\>.  
   > Follow the golden-repo workflow stage by stage. After each stage, stop and summarize what was written and what you need from me next. Do not invent client facts. Do not approve anything.

3. Claude should load the `golden-repo` skill (workflow + rules) and run or suggest the matching `/gr-*` stages.
4. You still supply files, answer questionnaires, and decide conflicts. Claude drafts; you own facts and approval.

**Tip:** Mode B is not “set and forget.” If Claude skips ahead, say: *Stop. Run only `/gr-intake` next.* If it invents fields, say: *Leave client-only fields TBD and open an OI.*

---

## Inputs you must prepare

Every non-code input is a **Markdown file** with front matter. Templates:

- [`skills/golden-repo/templates/inputs/document.md`](skills/golden-repo/templates/inputs/document.md)
- [`skills/golden-repo/templates/inputs/decision.md`](skills/golden-repo/templates/inputs/decision.md)
- [`skills/golden-repo/templates/inputs/answers.md`](skills/golden-repo/templates/inputs/answers.md)
- [`skills/golden-repo/templates/inputs/reference.md`](skills/golden-repo/templates/inputs/reference.md)

| Type | Typical content |
|---|---|
| `document` | BRD, epics, stories, UAT, policies, product docs |
| `decision` | Decision notes (status Open until confirmed) |
| `answers` | Filled packs from `/gr-questionnaire` (`## Q-…` headings) |
| `reference` | Dated snapshots of URLs (not pinned like code) |
| Code repo | Clone + **full 40-character** commit SHA (short SHAs rejected) |

Clients export Word/Excel to Markdown themselves and sign off the export. Do not put person names, secrets, credentials, or cardholder data in inputs or outputs — use **roles**.

---

## End-to-end workflow

```text
/gr-init
    ↓
/gr-intake          ← client Markdown (+ optional pin of code)
    ↓
/gr-explore         ← claims into the ledger
    ↓
/gr-decisions       ← decision notes → decision records
    ↓
/gr-code            ← inventories + claims-vs-code
    ↓
/gr-synthesize      ← draft glossary, domain model, rules, …
    ↓
/gr-gaps            ← open items, conflicts, readiness
    ↓
/gr-questionnaire   ← one pack per role  ──► humans answer
    ↓
/gr-answers         ← register answers, close what you can
    ↓  (repeat explore / gaps / questionnaire as needed)
/gr-verify          ← V1–V7 + review packet (MR description)
```

Optional anytime: `/gr-readiness` (score only). Plugin quality: `/gr-eval`.  
`/gr-refresh` (keep GR current when sources/code change) lands in Phase 7 — not available yet.

---

## Choosing the GR structure

Every GR follows a **structure**: a `structure.yaml` that names the pages (slots) the GR has, which are required,
and where the plugin keeps its own files (open items, source documents, evidence index, archive). Plugin scripts
look pages up by slot name, so the same commands work whatever the layout.

| Structure | Use when | Start with |
|---|---|---|
| `standard` | Regulated client, or no documentation habit: full governed tree, every page a stub | `/gr-init ...` (default) |
| `lean` | Unregulated product team: 11 required pages, others appear when content arrives, compliance asked once | `/gr-init ... --structure lean` |
| Bring your own | The client already has a doc layout (Brycer v0.6) | `/gr-structure --from <their folder>`, review, then `/gr-init ... --structure <file>` |
| Your own, from a pack | Small changes to a pack | a file with `extends: lean`, `drop_slots: [...]`, extra `slots:` |

- The GR's structure is `.gr/structure.yaml`, else `structure:` in `gr-profile.yaml`, else `standard`.
- `create: on-content` creates a page only when it has content; `required:` lists the pages that must exist.
- `--regulated true|false|unknown` on `/gr-init`: unless `true`, the six compliance fields become one
  `compliance-applicability` open item.
- `placement.py` gives each claim a target page from the slots' `kinds`; `/gr-synthesize` drafts those pages.
- Move an existing GR to another structure with
  `python skills/golden-repo/scripts/structure_migrate.py --repo <gr> --to lean|standard|<file> [--apply]`:
  pages move by slot name, links are rewritten, pages the target has no slot for go to `.gr/unplaced/`,
  nothing is deleted. Without `--apply` it only prints the plan.

Design: [docs/design/client-specific-gr-structure.md](docs/design/client-specific-gr-structure.md).

## Command cheat sheet

Replace paths with yours. Examples use a repo at `../pilots/my-client-golden`.

| Command | What it does | Example |
|---|---|---|
| `/gr-init` | Scaffold GR tree; client fields stay `TBD` + open items | `/gr-init --dest ../pilots/acme-lending-golden --id GR-ACME-001 --name "Acme Lending Pilot" --product PRD-ACME-001:acme-lending:Acme Lending API --project PRJ-ACME-001:acme-onboarding:Acme Onboarding:acme-lending` |
| `/gr-structure` | Propose a structure from the client's own docs (bring your own) | `/gr-structure --from "../Brycer-client-sources/Golden Repository - BRYCER" --out structure.proposed.yaml` |
| `/gr-intake` | Lint, hash, store, register inputs; pin code | `/gr-intake --repo ../pilots/acme-lending-golden path/to/brd.md path/to/decision.md` |
| `/gr-explore` | Slice inputs → explorers → claims/gaps ledger | `/gr-explore --repo ../pilots/acme-lending-golden --project acme-onboarding` |
| `/gr-decisions` | Decision notes → decision records | `/gr-decisions --repo ../pilots/acme-lending-golden --project acme-onboarding` |
| `/gr-code` | Pin, inventories, code explorers, `claims-vs-code.md` | `/gr-code --repo ../pilots/acme-lending-golden --product acme-lending --source ../tce-react --name tce-react --commit <40hex>` |
| `/gr-synthesize` | Draft connecting artifacts from ledger only | `/gr-synthesize --repo ../pilots/acme-lending-golden --project acme-onboarding` |
| `/gr-gaps` | Gaps ledger, conflict candidates, readiness table | `/gr-gaps --repo ../pilots/acme-lending-golden --project acme-onboarding` |
| `/gr-questionnaire` | Short question packs per role | `/gr-questionnaire --repo ../pilots/acme-lending-golden --project acme-onboarding` |
| `/gr-answers` | Intake answer packs → map → close open items | `/gr-answers --repo ../pilots/acme-lending-golden --project acme-onboarding path/to/answers-QP-SEC-01.md` |
| `/gr-verify` | V1–V7 + review packet; readiness reported not gated | `/gr-verify --repo ../pilots/acme-lending-golden --project acme-onboarding --offline` |
| `/gr-readiness` | Print readiness table only | `/gr-readiness --repo ../pilots/acme-lending-golden --project acme-onboarding` |
| `/gr-eval` | Score the plugin’s own eval packages | `/gr-eval` |

---

## Mode A walkthrough (manual)

1. **Init** — `/gr-init …` → confirm products/projects and OI list; nothing approved.
2. **Intake** — point at your Markdown files. Rejected files are not stored; fix lint and retry.
3. **Explore → decisions → code → synthesize → gaps** — one command at a time; skim ledger and draft artifacts after each.
4. **Questionnaire** — Claude writes packs under `questionnaires/`. Send each pack to the right **role**.
5. **Answers** — roles fill `answers` Markdown (template above). You run `/gr-answers` with those files.
6. **Verify** — `/gr-verify`. Use the review packet for an MR / review meeting. Humans approve in the golden repo’s approval log.

Practice path already started: [`../pilots/acme-lending-golden/`](../pilots/acme-lending-golden/) (init done; continue with intake of the Acme eval package inputs).

---

## Mode B walkthrough (guided)

Use this when you want Claude to generate as much of the GR as it safely can.

**Kickoff (paste and fill in):**

```text
Load the golden-repo / golden-repo-builder plugin workflow.

Goal: produce a draft golden repo at <DEST>.
- id: <GR-…>
- name: <Name>
- product: <ID:slug:Name>
- project: <ID:slug:Name:product-slug>

Inputs folder: <PATH TO MARKDOWN>
Code (optional): <repo path> @ <40-char SHA>

Rules:
1. Follow stages in order: init → intake → explore → decisions → code → synthesize → gaps → questionnaire → (wait for my answers) → answers → verify.
2. After each stage, stop: list files written, open items, and what you need from me.
3. Never invent client facts; leave client-only fields TBD with OI + role.
4. Never set status: approved.
5. Prefer the /gr-* commands (or the scripts they wrap) over free-form edits.
```

**What Claude can generate for you**

- Scaffold and folder layout  
- Intake register / hashes (from files you give)  
- Claims, gaps, conflict candidates  
- Draft decision records and synthesis docs (cited)  
- Role questionnaires  
- Verification report + review packet  

**What only humans (or client roles) provide**

- Source documents and decisions  
- Answers to questionnaire packs  
- Conflict resolutions and approvals  
- Real owner assignments and other client-only fields  

---

## What “done” looks like

- Golden repo tree exists under your `--dest`  
- Sources registered with SHA-256; originals untouched  
- Ledger has claims/gaps; conflicts are explicit, not silently merged  
- Synthesis artifacts are `draft` and cite `CLM-` ids  
- `/gr-verify` reports V1–V7 status and a review packet  
- A human still must approve before anything is treated as authoritative  

---

## Troubleshooting

| Symptom | What to do |
|---|---|
| `/gr` commands missing | Plugin not enabled; open this folder as the plugin root (needs `.claude-plugin/plugin.json`) |
| Intake rejects a file | Fix front matter / table rules; use templates under `skills/golden-repo/templates/inputs/` |
| Short commit SHA rejected | Use the full 40-character SHA |
| Claude fills TBD fields | Stop it; those need a client source or stay open items |
| Claude skips to synthesize | Tell it to run the previous stage command only |
| Want a quality check on the plugin itself | `/gr-eval` (eval packages + scorecard; not your client GR) |

---

## Related docs

- [`SPEC.md`](SPEC.md) — purpose, rules, workflow, verification layers  
- [`skills/golden-repo/SKILL.md`](skills/golden-repo/SKILL.md) — orchestration skill Claude loads  
- [`tasks/README.md`](tasks/README.md) — build phases (0–7) for plugin developers  
- [`tasks/phase-6-pilot.md`](tasks/phase-6-pilot.md) — first real client pilot (BRYCER / TCE)  
- [`tasks/phase-7-packaging.md`](tasks/phase-7-packaging.md) — refresh + marketplace packaging (upcoming)
