---
description: Propose a golden-repo structure from a client's own documentation folder (bring your own).
argument-hint: --from CLIENT_DIR [--out structure.proposed.yaml] [--id client-v1]
---

Run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/structure_infer.py" $ARGUMENTS`.

Then show the person the proposal: the slots with their path patterns and purposes, the module values, the
ID prefixes, the front-matter policy, and every `# review:` line. Do not accept it yourself. Once the Golden Repo
Steward agrees (record it as a decision), they start the repo with
`/gr-init ... --structure <path to the accepted file>`, or copy it to `.gr/structure.yaml` in an existing repo.

To start from a packaged structure instead and change a few slots, write a small file:

```yaml
id: client-v1
extends: lean            # or standard
drop_slots: [nfrs]
slots:
  runbook: {paths: ["projects/{project}/07-release-operations/runbook.md"], purpose: release}
```
