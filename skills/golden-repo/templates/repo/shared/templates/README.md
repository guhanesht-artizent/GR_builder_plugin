---
id: SHR-TPL-000
title: "Shared Templates"
artifact_type: index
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

# Shared Templates

Working templates for creating golden-repo artifacts. Approval status is tracked in [global/08-approved-patterns-templates](../../global/08-approved-patterns-templates/README.md).

| Template | Use for |
| --- | --- |
| [brd-template.md](brd-template.md) | Business requirements documents |
| [specification-template.md](specification-template.md) | Technical specifications |
| [decision-record-template.md](decision-record-template.md) | Product decisions (`OD-*`) |
| [risk-template.md](risk-template.md) | Risks (`RISK-*`) |
| [test-plan-template.md](test-plan-template.md) | Test plans |
| [release-plan-template.md](release-plan-template.md) | Release plans |
| [incident-template.md](incident-template.md) | Incidents and postmortems |
| [exception-request-template.md](exception-request-template.md) | Exception requests (`EXC-*`) |

Two templates live in their governing global sections: the [ADR template](../../global/03-engineering-architecture/architecture-decision-record-template.md) and the [data contract template](../../global/05-data-ai-governance/data-contract-template.md).
