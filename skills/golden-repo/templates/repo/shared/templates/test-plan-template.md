---
id: SHR-TPL-005
title: "Test Plan Template"
artifact_type: template
status: draft
owner_role: "Quality Lead"
approver_roles:
  - "Quality Lead"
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

# Test Plan Template

Copy the block below. Set `id`, `owner_role` and `approver_roles`, then start at `status: draft`.

````markdown
---
id: TP-NNN
title: ""
artifact_type: test-plan
status: draft
owner_role: "Quality Lead"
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

## Scope (waves, epics, stories)
## Test types (functional, boundary, fair lending, security, performance, data quality, adoption, negative, integration)
## Entry and exit criteria
## Environments and test data (synthetic only — no production extracts)
## Evidence required and sign-off roles
## Defect management
## Traceability (story → UAT → evidence)
````
