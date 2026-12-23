---
source_type: document
title: Northwind Claims BRD
provided_by_role: Product Owner
date: 2026-03-01
classification: confidential
supersedes: null
---

# Business Requirements

## Scope summary

First notice of loss (FNOL) claim SLA is **48 hours**.
Claims document retention is **7 years**.
Photo upload for damage evidence is **out of scope** for v1.
FNOL channel needs decision before build starts.
See the Claims Retention Schedule v2 for schedule details.

## System claims

FNOL intake endpoint exists.
API supports photo bulk upload.

## Stories

| Story ID | Epic | Title |
| --- | --- | --- |
| US-1 | E1 | Submit FNOL |
| US-2 | E2 | Assign adjuster |
| US-9 | E12 | Bulk photo upload |
