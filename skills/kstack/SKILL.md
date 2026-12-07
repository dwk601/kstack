---
name: kstack
description: Plan, implement, verify and deliver coding tasks.
disable-model-invocation: true
---

# kstack

Route explicitly to `../<skill-name>/SKILL.md`:
- Change: kstack-plan → kstack-execute. Publish/merge/deploy only via kstack-finish.
- Explain: kstack-understand. Diagnose/measure read-only: kstack-debug/kstack-perf.
- Review/prove: kstack-review/kstack-verify. Strip comments: kstack-no-comments.
- Prevent repeats/configure: kstack-improve/kstack-setup.

Finish scope without reasking; report unrelated improvements only. Target edits; size tests to repo. Run real checks (syntax/startup alone insufficient); never weaken them. Required check unavailable: BLOCKED. Acceptance unmet: partial. Stop at acceptance plus checks, named blocker or budget.

One writer per branch/worktree; workers never spawn workflows/agents. Reviewers/verifiers leave source unchanged. Plan/execute/finish/review coordinators: read `references/dispatch.md` before dispatch. Batch independent calls; update at start/milestones. Label results/evidence/blockers measured/inferred/guessed. Hand off open findings/evidence, not reasoning/transcripts. Report corrections and machine-checkable FAILs to kstack-improve; only it implements prevention.

## Temporary resources

Use `../kstack-finish/SKILL.md` inventory and cleanup rules without starting delivery. Results/inventory in chat/stdout only. No run files anywhere (logs/notes/reports/plans/state), redirects/tee, archives or leftover-path footer. Preserve product files, app logs/config/docs and user data; requested edits allowed. Limit output; delete only exact owned overflow logs, never sweep caches.

Unavoidable scratch: inventory under TMPDIR (empty/unset: platform default). For screenshots/short recordings exclude secrets/production data; show in chat, attach via PR host upload or say “shown in chat only”. Mermaid in chat/PR only. Proof supplements observed end state.

Before every settled return, without waiting for delivery: capture results, stop exact owned PIDs, remove safe owned scratch/disposable verifiers and confirm absence. Preserve unmerged/unique code; unsafe cleanup: partial, name blocker. Resume from chat and actual Git/PR state.
