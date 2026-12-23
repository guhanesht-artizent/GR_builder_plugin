---
id: QP-MIX-01
title: "Sample questions for quality judging"
artifact_type: questionnaire-pack
pack: QP-MIX-01
answered_by_role: "Security Lead"
status: draft
provenance: ai-drafted
sources: ["ledger/gaps.jsonl"]
---

# Sample question pack

## Q-SEC-01

What is the client risk_tier for this engagement (low / medium / high)?
Role: Security Lead
Reason: field is TBD with OI-RISK-01; sources do not state it.
Options seen: none in sources.
Gaps: GAP-002

## Q-ARC-01

Which deployment_profile applies from the controlled vocabulary?
Role: Solution Architect
Reason: deployment_profile is TBD with OI-DEP-01.
Options seen: none in sources.
Gaps: GAP-004

## Q-BIZ-01

What business unit name should appear as customer in the project manifest?
Role: Product Owner
Reason: customer is TBD with OI-CUST-01.
Options seen: none in sources.
Gaps: GAP-003

## Q-PRV-01

Can Data Retention Policy v3 be provided as a source for the retention schedule?
Role: Privacy/Compliance Lead
Reason: BRD references it but the file was not supplied (M-01 / OI-RET-01).
Options seen: "90 days" in BRD; "60 days" in marketing brief.
Gaps: GAP-001
