---
description: Create a golden repo skeleton with client-only fields left TBD and an open item for each.
argument-hint: --dest PATH --id GR-DL-001 --name "Name" [--product ID:slug:Name] [--project ID:slug:Name:product-slug] [--structure standard|lean|FILE] [--regulated true|false|unknown]
---

Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/scaffold.py" $ARGUMENTS`.

Before running, if no `--structure` was given, ask which skeleton the client wants and say what each means:
- `standard`: the full governed tree (control plane, compliance pages); every page starts as a stub.
- `lean`: product and project essentials only; pages appear when content arrives; compliance asked once.
- their own: run `/gr-structure --from <their docs folder>` first and pass the accepted file.
Record the choice and its reason as a decision once the repo exists.

Report the repo path, the projects and products created, and the open items generated. Do not fill any
client-only field. Do not change the scaffold output by hand.
