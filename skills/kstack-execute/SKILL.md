---
name: kstack-execute
description: Implement and verify reviewed tasks.
disable-model-invocation: true
---

# kstack-execute

First: `../kstack/SKILL.md`.

Use chat plan or request/code. Stop before publishing.

1. **Frame.** Base: request > project > default branch. Record SHA, create `kstack/<job>`, run baseline; resume without reset. Track task/agent/branch/base/head/verdict/evidence, baseline failures and resource inventory in chat.
2. **Build.** Once dependencies integrate, dispatch `python3 "$MODELS" cmd workers` on own branches/worktrees off integration. Brief files/checks/base SHA/dependencies; implement, check, commit, return dispatch-format stdout. The frozen audit reviews all tasks; task-mode `reviewer` (`../kstack-review/SKILL.md`) only when dependents build on risky work (security/data/migrations/concurrency/public API) or weaker worker models. FAIL → worker up to `execution.max_fails`; BLOCKED costs no strike, fix environment or partial. No report: stop old writer, retry fresh while progressing, then gap. Skip blocked dependents; retain work.
3. **Integrate serially.** Pause writer; rebase/check/fast-forward. Worker resolves conflicts. Record post-rebase tip/evidence/integration SHA; unlock dependents. Account for started agents/tasks/repairs before freeze; unfinished = partial. Prove `git merge-base --is-ancestor <worker-tip> <frozen-head>`, not tip equality. Reprove after rewrites or retain refs.

## Verification swarm (also for finish; no implementation)

Brief base/head, scenarios (infer from diff/repo), pass criteria, commands. Follow `../kstack-finish/references/efficiency.md`. At frozen head: `git worktree add --detach <path> <sha>`; `python3 "$MODELS" cmd verifiers --index <lane>`.

- Audit: kstack-review. Gates: full checks/lint/typecheck; coordinator eligible.
- Live: kstack-verify mapped features + changed behavior; compare main scenario to base.
- Perf: kstack-perf targets, read-only.
- Formal: for plan flags use repo-framework property tests (TLA+/Lean only with tooling). Each must fail on deliberate mutation in disposable verifier checkout only; revert before worktree removal. Never weaken properties; counterexamples are findings. No flags: justified N/A.

Return `base/head | PASS/FAIL/BLOCKED | commands + evidence`; justify N/A. Missing evidence: retry while progressing, then gap. Count base defects only if copied/worsened/exposed by change.

Repeat repairs via steps 2–3, batching lane findings, until pass within `execution.max_fails`/`finish.max_fix_rounds`. Small repair/rebase: one independent verifier inspects diff, reruns gates and affected/failed scenarios, justifies per-lane reuse. Large/new behavior: full swarm within budget; exhaustion partial. Report tasks/SHAs/checks/verdicts, lanes/findings/gaps. Completion needs acceptance, required lanes, cleanup/readback; distinguish delivery-resource and diagnostic cleanup.
