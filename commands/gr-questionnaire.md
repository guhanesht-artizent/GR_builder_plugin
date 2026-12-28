---
description: Write one short question pack per client role from the gaps ledger.
argument-hint: --repo PATH [--project SLUG]
---

Start the `gr-questionnaire-writer` agent with the repo path and project. It writes
`questionnaires/QP-<AREA>-NN.md` files and sets `question` on each gap in `ledger/gaps.jsonl`.

Then run `python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/validate.py" <repo> --layers V1` and
`python "${CLAUDE_PLUGIN_ROOT}/skills/golden-repo/scripts/lint_questionnaire.py" --repo <repo>` and report any block.
On a block, send the findings back to the writer agent once and lint again. Report the packs and the
question count per pack.
