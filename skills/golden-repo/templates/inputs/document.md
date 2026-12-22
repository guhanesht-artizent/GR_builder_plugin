---
source_type: document
title: "<document title>"
provided_by_role: "<role, never a person name>"
date: YYYY-MM-DD
classification: confidential        # public | internal | confidential | restricted | regulated
supersedes: null                    # or the SRC- id this replaces
---

# <Document title>

Use headings for structure. Each table sits under its own heading, has one ID column
(first column, unique values), and is the only table under that heading.

## <Section heading>

<text>

## <Table heading>

| <Item> ID | ... |
| --- | --- |

<!--
FILLED EXAMPLE
---
source_type: document
title: "Lending onboarding requirements"
provided_by_role: "Product Owner"
date: 2026-10-20
classification: confidential
supersedes: null
---

# Lending onboarding requirements

## Scope

Commercial loan onboarding for existing customers only.

## User Stories

| Story ID | Persona | Story | Acceptance criteria |
| --- | --- | --- | --- |
| US-A1-1 | Relationship Manager | As an RM I can see a borrower's open loans | Given a borrower, when I open the profile, then all open loans are listed |
| US-A1-2 | Relationship Manager | As an RM I can flag a covenant breach | Given a breach, when I flag it, then the credit team is notified |
-->
