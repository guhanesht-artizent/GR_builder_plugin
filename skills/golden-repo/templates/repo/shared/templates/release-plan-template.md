---
id: SHR-TPL-006
title: "Release Plan Template"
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

# Release Plan Template

Copy the block below. Set `id`, `owner_role` and `approver_roles`, then start at `status: draft`.

````markdown
---
id: REL-NNN
title: ""
artifact_type: release-plan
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

# <Release>

## Approved scope (link baseline)
## Test evidence
## Security evidence
## Change approval
## Cutover plan
## Rollback plan
## Runbooks, SLOs, monitoring links
## Support model
## Go / no-go decision record
````
