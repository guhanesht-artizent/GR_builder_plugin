---
description: Lint, hash, store and register client inputs; pin code repos.
argument-hint: --repo PATH [--project SLUG] FILE...
---

For client documents, decisions, answers and references, run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/intake.py" $ARGUMENTS`.
A rejected input is not stored. Print each `file:line: message` it returns.

For a code repo, run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/pin.py" $ARGUMENTS` with a full 40-character commit SHA. A short SHA is
rejected; do not shorten it.

Then run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/validate.py" <repo> --layers V2,V3` and report the result.
