# Client-only fields

These values exist only in the client's head or records. The tool never fills them from inference, code, or a similar client.
Until a client source states the value, the field is `TBD`, an `OI-` records it, and a gap (`GAP-`) names the role to ask.
A value is accepted only with a citation to a `document`, `decision` or `answers` source. Code and `reference` sources cannot set these (code does not overrule the client).

| # | Field | Where it lives | ask_role | Priority | Question area |
| --- | --- | --- | --- | --- | --- |
| 1 | Customer (business unit or customer name) | `project-manifest.customer` | Product Owner | M | `Q-BIZ` |
| 2 | Risk tier (`low`/`medium`/`high`) | `project-manifest.risk_tier` | Security Lead (with Privacy/Compliance Lead) | H | `Q-SEC` |
| 3 | Deployment profile | `project-manifest.deployment_profile`; `repo-manifest` and `product-manifest.approved_deployment_profiles` | Solution Architect (with Security Lead) | H | `Q-ARC` |
| 4 | Owners per role (which person fills each golden-repo role, recorded outside the repo; the repo holds roles only) | approval log; `responsibility-model.md` | Golden Repo Steward (sponsor confirms) | H | `Q-GOV` |
| 5 | Authoritative systems (backlog, source code, test evidence, service management) and sync direction | `project-manifest.authoritative_systems` | Delivery Lead | H | `Q-DEL` |
| 6 | Regulatory scope (applicable regulations, jurisdictions) | `00-governance/regulatory-applicability.md`; `global/04-…/regulatory-applicability-matrix.md` | Privacy/Compliance Lead | H | `Q-PRV` |
| 7 | KPI targets (numbers and baselines) | `01-business-product/business-case-and-outcomes.md` | Product Owner | M | `Q-BIZ` |
| 8 | Retention (schedule, legal hold, deletion approval) | `global/00-control-plane/retention-and-disposal.md`; `00-governance/records-retention-and-evidence-plan.md` | Privacy/Compliance Lead | M | `Q-PRV` |
| 9 | Risk appetite | `global/01-company/risk-appetite.md` | Security Lead (with Privacy/Compliance Lead) | H | `Q-SEC` |
| 10 | Security baseline (control set) | `global/04-…/security-control-baseline.md`; `project-manifest.applicable_control_profiles` | Security Lead | H | `Q-SEC` |
| 11 | Policy index | `global/01-company/policy-index.md` | Golden Repo Steward | M | `Q-GOV` |

Machine-readable form for scripts (gaps, V5). Keep in step with the table:

```yaml
client_only_fields:
  - {field: project-manifest.customer,                     ask_role: Product Owner,           priority: M}
  - {field: project-manifest.risk_tier,                    ask_role: Security Lead,           priority: H, applies_when: regulated}
  - {field: project-manifest.deployment_profile,           ask_role: Solution Architect,      priority: H}
  - {field: repo-manifest.approved_deployment_profiles,    ask_role: Solution Architect,      priority: H}
  - {field: product-manifest.approved_deployment_profiles, ask_role: Solution Architect,      priority: H}
  - {field: role-owners,                                   ask_role: Golden Repo Steward,     priority: H}
  - {field: project-manifest.authoritative_systems,        ask_role: Delivery Lead,           priority: H}
  - {field: regulatory-scope,                              ask_role: Privacy/Compliance Lead, priority: H, applies_when: regulated}
  - {field: kpi-targets,                                   ask_role: Product Owner,           priority: M}
  - {field: retention,                                     ask_role: Privacy/Compliance Lead, priority: M, applies_when: regulated}
  - {field: risk-appetite,                                 ask_role: Security Lead,           priority: H, applies_when: regulated}
  - {field: security-baseline,                             ask_role: Security Lead,           priority: H, applies_when: regulated}
  - {field: policy-index,                                  ask_role: Golden Repo Steward,     priority: M, applies_when: regulated}
```

Rules:
- `applies_when: regulated` fields are asked one by one only when the client is regulated (`gr-profile.yaml`
  `regulated: true`, or the standard structure). When regulation is `unknown` they are asked once, as
  `compliance-applicability`; when `false` they are not asked.
- `TBD` without a matching `OI-` fails V5.
- A stub file (`provenance: stub`) for one of these stays a stub until a client source arrives; the writer must not draft its content.
- In the sample, a value decided in a meeting with no document (e.g. deployment profile via ADR-001) is accepted only once a `decision` input records it; until then it is "decided, approval record pending" and keeps its OI open.
