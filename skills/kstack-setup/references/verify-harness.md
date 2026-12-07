# Verification harness

Discover surface/run/drive/observe/isolation from repo, prefer existing harnesses. `.kstack/project.json` `verify`: `launch`, `ready` (usable), `doctor` (read-only ownership/health), `teardown` (own processes only).

`.kstack/verify/`: driver recipe + `features/` file per user-facing feature: subfeatures, user entrypoints, commands/stable selectors, observed end state, gotchas, optional `paths`. Missing prerequisites: BLOCKED, note in gotchas; never weaken journey.

Prove launch → ready → doctor → one mapped journey → teardown; tear down on failure too.
