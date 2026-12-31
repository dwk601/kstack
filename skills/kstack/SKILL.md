---
name: kstack
description: Plan, implement, verify and deliver coding tasks.
disable-model-invocation: true
---

# kstack

Route explicitly to `../<skill-name>/SKILL.md`:
- Change: kstack-plan → kstack-swarm. Publish/merge/deploy only via kstack-finish.
- Review/prove: kstack-review/kstack-verify.
- Configure models: kstack-setup.

Finish scope without reasking; report unrelated improvements only. Size tests to repo. Run real checks (syntax/startup alone insufficient); never weaken them (that hides regressions). Required check unavailable: BLOCKED. Acceptance unmet: partial. Stop at acceptance plus checks, named blocker or budget.

As lead, delegate all coding per `../kstack-swarm/SKILL.md`; assigned workers/owners do their own. Independent proof needs a nonauthor, ideally another model. Before dispatch read `references/dispatch.md`; brief goal, why, acceptance, remaining fail/fix rounds and deadline. One writer per branch/worktree (no racing commits). Agents may start agents, each registered with the lead first. Reviewers/verifiers leave source unchanged (verdicts bind to checked revisions). Hand off findings/evidence, not reasoning/transcripts.

## Temporary resources

Use `../kstack-finish/SKILL.md` inventory without starting delivery. Results/inventory in chat/stdout only. The job decision log (`kstack-log`) is the only run file. Preserve user files and data. Delete only exact owned files, never sweep caches.

Unavoidable scratch: inventory under TMPDIR (empty/unset: platform default). Exclude secrets/production data from captures.

Before every settled return, without waiting for delivery: capture results, stop exact owned PIDs, follow `../kstack-finish/references/cleanup.md` for owned scratch and disposable verifiers. Name cleanup blockers. Resume from chat, job log and actual Git/PR state. The log is not disposable scratch.
