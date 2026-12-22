---
description: Create a golden repo skeleton with client-only fields left TBD and an open item for each.
argument-hint: --dest PATH --id GR-DL-001 --name "Name" [--product ID:slug:Name] [--project ID:slug:Name:product-slug]
---

Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/scaffold.py" $ARGUMENTS`.

Report the repo path, the projects and products created, and the open items generated. Do not fill any
client-only field. Do not change the scaffold output by hand.
