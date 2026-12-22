---
id: SHR-TPL-001
title: "BRD Template"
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

# BRD Template

Copy the block below. Set `id`, `owner_role` and `approver_roles`, then start at `status: draft`.

````markdown
---
id: BRD-NNN
title: ""
artifact_type: business-requirements-document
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

# <Title>

## Business problem
## Desired outcomes and success measures
## Value hypothesis
## Scope and non-goals
## Personas and journeys
## Business rules and decision tables
## Requirements (link epics / stories)
## Assumptions, dependencies, constraints
## Open questions
## Traceability (outcome → requirement → acceptance criteria → test evidence → release decision)
````
