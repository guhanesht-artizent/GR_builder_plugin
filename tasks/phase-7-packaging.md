# Phase 7: Refresh and packaging

**Model:** claude-sonnet-5-5 · **Reads:** SPEC.md §7 step 11

## Tasks
- [ ] T7.1 `/gr-refresh`: superseded input → archive + re-explore; new decision → link + re-verify affected; new commit → re-verify claims whose cited lines changed (via per-file hashes)
- [ ] T7.2 Scheduled refresh/verify runs
- [ ] T7.3 Plugin README: install, commands, input templates, model routing, thresholds
- [ ] T7.4 Version and publish to the internal marketplace
- [ ] T7.5 Dry run with a second team on a different client

## Exit criteria
- A second team builds a golden repo without help.

## Prompt
```
Read SPEC.md and tasks/phase-7-packaging.md. Do T7.1–T7.4. Tests for refresh logic with fixture diffs. Tick tasks.
```
