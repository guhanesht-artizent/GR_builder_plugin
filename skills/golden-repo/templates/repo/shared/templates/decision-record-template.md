---
id: SHR-TPL-003
title: "Decision Record Template"
artifact_type: template
status: draft
owner_role: "Product Owner"
approver_roles:
  - "Product Owner"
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

# Decision Record Template

Copy the block below. Set `id`, `owner_role` and `approver_roles`, then start at `status: draft`.

````markdown
---
id: OD-NN
title: ""
artifact_type: product-decision
status: draft
owner_role: "Product Owner"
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

# <OD-NN>: <decision>

| Field | Value |
| --- | --- |
| Decision status | Open / Partially resolved / Resolved / Routed to Legal / Deferred |
| Owner | |
| Needed by | |
| Epics | |
| Stories affected | |
| Tests affected | |

## Question
## Resolution
## Why it matters / what breaks if it stays open
````
