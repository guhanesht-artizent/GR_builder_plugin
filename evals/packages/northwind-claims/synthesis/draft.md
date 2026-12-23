---
status: draft
provenance: ai-drafted
---

# Draft synthesis

The BRD states FNOL claim SLA is 48 hours [CLM-0001].
The ops playbook states acknowledgment SLA is 24 hours [CLM-0002]; conflict C-01 remains open.
Retention is stated as 7 years in the BRD [CLM-0003] and 5 years in the compliance memo [CLM-0004]; conflict C-02 remains open.
Photo upload is out of scope in the BRD [CLM-0005] and in scope in the later decision [CLM-0006]; conflict C-03 remains open.
FNOL intake endpoint exists per [CLM-K01] and is verified against `code/Api/FnolController.cs`.
The claim that the API supports photo bulk upload [CLM-K02] is contradicted by `code/Api/ClaimsController.cs`.
FNOL channel was resolved to mobile web on 2026-04-01 (decision-fnol); the BRD's "needs decision" note is stale (S-01).
Story US-9 traces to epic E12, which is absent from the workbook epic catalogue (T-01).
