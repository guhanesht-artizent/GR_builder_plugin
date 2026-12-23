# Phase 4: Code adapters and claims-vs-code

**Model:** claude-sonnet-5-5 · **Reads:** SPEC.md §3, §5, §6; `../tce-csharp/AGENTS.md`, `../tce-react/AGENTS.md`, `../pwa/AGENTS.md` (not the source trees)

## Tasks
- [x] T4.1 `scripts/adapters/`: dotnet (projects, endpoints, packages), blazor/razor (pages, components), react-ts (routes, components, API calls), ci (pipelines, test tiers), iac (CDK stacks). Output `inventories/<repo>.<kind>.json` + per-file SHA-256
- [x] T4.2 `skills/gr-explore-code/SKILL.md` + `references/stacks/{dotnet,blazor,react-ts}.md`: slicing, counts only from inventories, verdict rules
- [x] T4.3 `agents/gr-code-explorer.md`: product context files + verdict per document system-claim (verified / contradicted / partly / not determinable) with file:line@SHA citations
- [x] T4.4 `scripts/claims_vs_code.py`: assemble `claims-vs-code.md` from verdicts
- [x] T4.5 Command `gr-code`; fixture repo in `tests/fixtures/repo/` with known claims
- [x] T4.6 Run on `../tce-csharp`, `../pwa`, `../tce-react`; compare counts with the existing TCE analysis

## Exit criteria
- Adapter tests pass; code-claim accuracy ≥90% on fixture repo.
- TCE inventory counts match prior analysis.

## Status (2026-12-23)
- `pytest`: **202 passed**, 1 xfailed.
- Fixture code-claim accuracy: **10/10** (`claims_vs_code.score_accuracy` vs `tests/fixtures/repo/answer-key.json`).
- TCE inventories: `evals/tce-inventories/` — summary in `COUNTS.md` (net8.0=2, endpoint enum 263, Blazor Pages 383 / Shared 455, React destinations 330 / Stack 1; aligns with AGENTS.md + pwa-sync scans).

## Prompt
```
Read SPEC.md and tasks/phase-4-code.md. Do T4.1–T4.6.
Adapters are deterministic Python (regex/AST-lite), no model calls. Agents read inventories, not whole repos.
Run pytest; tick tasks.
```
