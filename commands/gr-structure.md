---
description: Propose a golden-repo structure from a client's own documentation folder (bring your own).
argument-hint: --from CLIENT_DIR [--out FILE] [--id ID]  |  migrate --repo GR --to lean|standard|FILE [--apply]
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

## Moving an existing GR

If the first argument is `migrate`, run
`python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/structure_migrate.py" <the remaining arguments>`
without `--apply` first and show the plan: moves, pages going to `.gr/unplaced/`, and files in no slot. Apply only
after the person agrees, then report the MISSING required pages it prints.
