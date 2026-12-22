---
id: SHR-TPL-008
title: "Exception Request Template"
artifact_type: template
status: draft
owner_role: "Golden Repo Steward"
approver_roles:
  - "Golden Repo Steward"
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

# Exception Request Template

Copy the block below. Set `id`, `owner_role` and `approver_roles`, then start at `status: draft`.

````markdown
---
id: EXC-NNN
title: ""
artifact_type: exception
status: draft
owner_role: "Golden Repo Steward"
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

# <EXC-NNN>: <exception>

| Field | Value |
| --- | --- |
| Standard / control affected | |
| Requested by (role) | |
| Reason | |
| Scope (project, environment, data) | |
| Compensating controls | |
| Risk assessment | |
| Approver roles | |
| Approved on | |
| Expires on | |
| Review date | |
````
