# Build tasks

One file per phase. Do them in order; each lists its model, inputs, tasks, exit criteria and a ready-to-paste prompt.

| Phase | File | Model | Size |
|---|---|---|---|
| 0 Contracts | [phase-0-contracts.md](phase-0-contracts.md) | Opus | 3–4 days |
| 1 Intake and checks | [phase-1-intake.md](phase-1-intake.md) | Sonnet | 1–1.5 wk |
| 2 Gaps and questions | [phase-2-gaps.md](phase-2-gaps.md) | Sonnet | 1.5–2 wk |
| 2 open gaps | [phase-2-open-gaps.md](phase-2-open-gaps.md) | Sonnet | after phase 2 |
| 3 Explorers and synthesis | [phase-3-explorers.md](phase-3-explorers.md) | Sonnet + Opus review | 2 wk |
| 3 open gaps | [phase-3-open-gaps.md](phase-3-open-gaps.md) | Sonnet | after phase 3 Opus review |
| 4 Code | [phase-4-code.md](phase-4-code.md) | Sonnet | 1.5–2 wk |
| 5 Eval harness | [phase-5-evals.md](phase-5-evals.md) | Opus keys, Haiku fixtures | 1–1.5 wk |
| 6 TCE pilot | [phase-6-pilot.md](phase-6-pilot.md) | per runtime routing | 2 wk + client |
| 7 Packaging | [phase-7-packaging.md](phase-7-packaging.md) | Sonnet | 1 wk |

## Session rules (token budget)

1. `/clear` at the start of each phase. State lives in files, not chat.
2. Read only `SPEC.md`, the phase file, and the files it names.
3. Tick checkboxes in the phase file as tasks finish; that is the progress record.
4. Prove with `pytest` or eval scores, not model review. One Opus review per phase, at the end:
   `Review the changes for phase N against SPEC.md. Defects only, max 10, ranked by severity.`
5. Escalate a bug to Fable only after two failed Sonnet attempts.
6. Never paste whole sample files into chat; reference paths.
