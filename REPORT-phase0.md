# Phase 0 report: sample vs schemas

Generated 2026-12-22 by `skills/golden-repo/scripts/check_sample.py` against `sample_golden_repo/`. No model calls.

## Totals

| Checked as | Pass | Fail |
| --- | --- | --- |
| `artifact-front-matter` | 252 | 3 |
| `input-answers` | 1 | 0 |
| `input-decision` | 1 | 0 |
| `input-document` | 1 | 0 |
| `input-reference` | 1 | 0 |
| `product-manifest` | 2 | 0 |
| `project-manifest` | 1 | 0 |
| `repo-manifest` | 1 | 0 |
| **all** | **260** | **3** |

Markdown files without front matter (not checked): 0

## Failure patterns

| Count | Error (values elided) |
| --- | --- |
| 2 | (root): '…' is a required property |
| 2 | artifact_type: '…' is not one of ['…', '…', '…', '…', '…', '…', '…', '…', 'che... |
| 2 | source_of_truth: '…' was expected |
| 1 | decision_status: '…' is not one of ['…', '…', '…', 'Open... |

## Failures by file

- `products/agentic-banking-solutions/integrations/kinective-gateway/developer-guide.md` (artifact-front-matter)
  - (root): 'source_sha256' is a required property
  - artifact_type: 'interface-contract' is not one of ['repository-readme', 'project-readme', 'charter', 'governance-model', 'standard', 'policy', 'process', 'principles', 'che...
  - source_of_truth: 'golden-repo' was expected
- `products/agentic-banking-solutions/integrations/kinective-gateway/schema/README.md` (artifact-front-matter)
  - (root): 'source_sha256' is a required property
  - artifact_type: 'interface-contract' is not one of ['repository-readme', 'project-readme', 'charter', 'governance-model', 'standard', 'policy', 'process', 'principles', 'che...
  - source_of_truth: 'golden-repo' was expected
- `projects/relationship-intelligence-v1/03-design-architecture/adr/adr-010-wave-0-builds-against-platform-mocks.md` (artifact-front-matter)
  - decision_status: 'Decided in principle 2026-12-11; Q5 split to confirm (OI-059)' is not one of ['Resolved', 'Resolved — tracked elsewhere', 'Open — partially resolved', 'Open...

## Classification of failures

Every failure is a **known sample gap**: the sample breaks its own vocabularies or metadata contract. None is a schema bug, so the schemas were not loosened.

| File(s) | Failure | Why it is a sample gap | Fix belongs in |
| --- | --- | --- | --- |
| `products/agentic-banking-solutions/integrations/kinective-gateway/developer-guide.md`, `.../schema/README.md` | `artifact_type: interface-contract` | Not in `shared/controlled-vocabularies/artifact-types.yaml` (closest: `interface-catalog`, `integration-specification`). | Sample: add the type to the vocabulary or retype. |
| same two files | `source_of_truth: external` | `shared/schemas/artifact-metadata.yaml` allows only `golden-repo`. | Sample: decide whether external reference copies are allowed; if so, extend the contract. |
| same two files | `source_sha256` missing | `provenance: source-original` but no hash; the source is a web page (`sources:` is prose, not a path). Under SPEC §3 this is a `reference` input (snapshot + hash), not a `source-original` artifact. Breaks rule 1 (originals hashed). | Builder intake: register as `reference` with SHA-256. |
| `projects/relationship-intelligence-v1/03-design-architecture/adr/adr-010-...md` | `decision_status: "Decided in principle 2026-12-11; Q5 split to confirm (OI-059)"` | Free text, not a value from `decision-status.yaml`. Should be `Open — partially resolved` with the note in the body. | Sample. |

## Schema decisions taken from the sample (not failures, recorded for review)

- **Provenance `derived-from-code`**: used by 42 sample files and named in SPEC §6, but missing from the sample's `provenance.yaml`. Added to the template vocabulary and the schema.
- **Decision status**: artifact schema uses the sample's six values plus `Superseded` (SPEC §6). Client `decision` inputs use the SPEC's simpler `Open | Resolved | Superseded`.
- **Conflict prefix**: SPEC says `C-`, sample uses `SC-`. Both validate (`references/ids.md`).
- **TBD**: allowed only on client-only fields (`customer`, `risk_tier`, `deployment_profile`, `approved_deployment_profiles`, `authoritative_systems.*`, `global_baseline_version`). The schema cannot check that a matching `OI-` exists; that is a V5 script check (later phase).
- **Dates**: YAML dates are read as strings and must be `YYYY-MM-DD` or null.
- **`product-manifest`** schema added (13 schemas, one more than T0.3 lists): the sample has two product manifests and the manifest contract defines product fields.
- **`roles.yaml`**: the template keeps only `golden_repo_roles`. The sample's product access roles are client content.
- **Agent skill preload (T0.7)**: see SPEC §11. An agent's `skills:` front matter preloads skills. Whether it works for plugin agents is not yet confirmed; phase 3 must test it.

## Not checked in phase 0

CSV bodies, `sources:` path resolution, ID uniqueness, links, hashes of `source-documents/`. These are V1–V4 (later phases).
