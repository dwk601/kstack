---
name: kstack-swarm
description: Implement and verify through a lead with registered workers or PR owners.
disable-model-invocation: true
---

# kstack-swarm

First: `../kstack/SKILL.md`; before dispatch `../kstack/references/dispatch.md`.

Use chat plan or request/code. Lead = the session talking to the user; it owns acceptance, assignments, concurrency and the job log.

| Mode | Lead | Implementation |
|---|---|---|
| Normal feature/bug | acceptance, scope | one worker implements, runs focused checks, fixes |
| Autopilot-full (on request; needs `HERDR_ENV=1`, else BLOCKED) | approves queue with user; never edits code | one owner per PR using `workers`; builds, fixes, merges only its own PR; separate testers per PR |
| Large/unusual | measurable done; build the check first; riskiest ready piece first, by dependencies | small increments; parallelize only independent ones; prove a piece before dependents that need it |

Normal and Large/unusual stop before publishing; publish only via `../kstack-finish/SKILL.md`.

## Log

`~/.local/state/kstack/<job>.jsonl`, written only by `scripts/kstack-log` (LOG in dispatch). Lead: `python3 "$LOG" start JOB --lead ID --repo OWNER/REPO` (no `--repo`: local-only, cannot merge). Register every agent with its actual parent before starting it; role is one of the model roles. An agent ID is a logical agent: a redispatched process (repair, merge, one-shot or replacement for a lost one) keeps it once the old process is confirmed stopped, noted by a decision; never re-register. One job per PR: resume its log, never start another; there is no handoff. Record decisions, results and blockers: `python3 "$LOG" decision JOB --by ID --text TEXT`; no secrets or transcripts. Track from `python3 "$LOG" show JOB` plus Git/PR state, not transcripts or status polling. Log identities are assertions, not authentication.

## Run

1. **Frame.** Base: request > default branch. Record SHA, create `kstack/<job>`, reuse a known baseline, establishing one only where comparison is needed; resume without reset. Inventory resources.
2. **Build.** Dispatch `workers` per `../kstack/references/dispatch.md` on own branch/worktree. Brief acceptance, files, checks, base SHA, dependencies; implement, run focused checks on the change, commit. Bugs: reproduce first; the repro fails before the fix and passes after. No report: stop old writer, retry fresh while progressing, then gap. BLOCKED costs no repair round: fix environment or partial.
3. **Integrate serially.** Pause writer; rebase/fast-forward; worker resolves conflicts. Record post-rebase tip, evidence and integration SHA. Unlock dependents only after proof; skip blocked ones, retain work. Prove `git merge-base --is-ancestor <worker-tip> <frozen-head>`; reprove after rewrites or retain refs. Account for started agents, tasks and repairs before freeze; unfinished = partial.
4. **Verify.** The lead dispatches testers: never the lead, the owner, an author or a descendant of the owner or any author. At frozen head: `git worktree add --detach <path> <sha>`; dispatch `verifiers` per dispatch.md (`--index <lane>`). Once per frozen revision, `reviewer` audits (kstack-review) and `verifiers` run required checks and live scenarios (kstack-verify); the lead aggregates, never reruns. Count base defects only if copied, worsened or exposed by the change. Lead records one verdict per round over all testers, against the current base branch tip: `python3 "$LOG" test JOB --pr N --head SHA --base-ref REF --base-sha SHA --tester ID --result PASS|FAIL|BLOCKED --evidence TEXT` (repeat `--tester`; `--pr` needs a logged owner; without it a result authorizes no merge, and a non-PASS voids PASSes at that head). Missing lane: BLOCKED.
5. **Repair.** Owner/worker fixes batched findings. Testers never fix. Reuse a verdict only for identical head, base branch, base tip, acceptance and execution conditions with no later invalidating result. A changed head or base needs a fresh independent verdict: recheck affected behavior and applicable gates, wider only when impact warrants. Never reuse stale or superseded authorization. Stay within `finish.max_fix_rounds`; exhaustion: partial.

## PRs and merge

The PR owner is a `workers` agent, never the lead; redispatch it to repair or merge. Once numbers exist: `python3 "$LOG" owner JOB --pr N --agent ID` (owner counts as author); record every other contributor, also late: `python3 "$LOG" author JOB --pr N --agent ID`. Only the lead records approval, after the user approves the named PRs: `python3 "$LOG" approve JOB --by ID --pr N` (repeat `--pr`). Proposed work goes in decisions. Owners publish and merge via kstack-finish. `merge-pr` runs one merge at a time on this machine; after base advances, remaining PRs need a fresh verdict.

Report tasks/SHAs/checks/verdicts, lanes/findings/gaps.
