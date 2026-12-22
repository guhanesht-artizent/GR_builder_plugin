---
id: SHR-TPL-007
title: "Incident Template"
artifact_type: template
status: draft
owner_role: "Operations Owner"
approver_roles:
  - "Operations Owner"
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

# Incident Template

Copy the block below. Set `id`, `owner_role` and `approver_roles`, then start at `status: draft`.

````markdown
---
id: INC-NNN
title: ""
artifact_type: incident
status: draft
owner_role: "Operations Owner"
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

# <Incident>

## Summary and impact
## Timeline
## Detection
## Root cause
## Resolution
## Data / regulatory impact assessment (route to Privacy/Compliance Lead and Legal where applicable)
## Follow-up actions and owners
````
