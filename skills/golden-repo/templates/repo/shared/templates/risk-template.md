---
id: SHR-TPL-004
title: "Risk Template"
artifact_type: template
status: draft
owner_role: "Delivery Lead"
approver_roles:
  - "Delivery Lead"
applies_to:
  - "{{golden-repo-id}}"
related_requirements: []
related_controls: []
data_classification: confidential
effective_date: null
review_due: null
supersedes: []
source_of_truth: golden-repo
provenance: ai-drafted
sources:
  - "global/00-control-plane/astra-golden-repo-setup-guide.md#19-global08-approved-patterns-templates-and-global09-agent-registry"
---

# Risk Template

Copy the block below. Set `id`, `owner_role` and `approver_roles`, then start at `status: draft`.

````markdown
---
id: RISK-<scope>-NNN
title: ""
artifact_type: risk
status: draft
owner_role: "Delivery Lead"
approver_roles: []
applies_to: ["PRJ-<id>"]
related_requirements: []
related_controls: []
data_classification: confidential
effective_date: null
review_due: null
supersedes: []
source_of_truth: golden-repo
provenance: authored
sources: []
---

# <RISK-ID>: <risk>

| Field | Value |
| --- | --- |
| Category | |
| Likelihood | |
| Impact | |
| Owner role | |
| Affected epics / requirements | |
| Related controls | |
| Treatment (avoid / mitigate / transfer / accept) | |
| Mitigation actions | |
| Trigger / early warning | |
| Status | open / mitigating / closed |
````
