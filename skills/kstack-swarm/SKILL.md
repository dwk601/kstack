---
name: kstack-swarm
description: Implement and verify through a lead with registered workers or PR owners.
disable-model-invocation: true
---

# kstack-swarm

First: `../kstack/SKILL.md`.

Use chat plan or request/code. Lead = the session talking to the user; it owns acceptance, assignments, concurrency and the job log.

| Mode | Lead | Implementation |
|---|---|---|
| Normal feature/bug | scope | one worker |
| Autopilot-full (on request; needs `HERDR_ENV=1`, else BLOCKED) | approves queue with user | one owner per PR using `workers`; separate testers per PR |
| Large/unusual | measurable done; build the check first; riskiest ready piece first, by dependencies | small increments; prove a piece before dependents that need it |

Normal and Large/unusual stop before publishing.

## Log

`~/.local/state/kstack/<job>.jsonl`, written only by `scripts/kstack-log` (LOG in dispatch). Lead: `python3 "$LOG" start JOB --lead ID --repo OWNER/REPO` (no `--repo`: local-only, cannot merge). An agent ID is a logical agent: a redispatched process (repair, merge, one-shot or replacement for a lost one) keeps it once the old process is confirmed stopped, noted by a decision; never re-register. One job per PR: resume its log, never start another; there is no handoff. Record decisions, results and blockers: `python3 "$LOG" decision JOB --by ID --text TEXT`; no secrets or transcripts. Track from `python3 "$LOG" show JOB` plus Git/PR state, not transcripts or status polling. Log identities are assertions, not authentication.

## Run

1. **Frame.** Base: request > default branch. Record SHA, create `kstack/<job>`, reuse a known baseline, establishing one only where comparison is needed, and record relevant baseline failures; resume without reset.
2. **Build.** Dispatch `workers` on own branch/worktree. Brief files, checks, base SHA, dependencies; implement, run focused checks on the change, commit. Bugs: reproduce first; the repro fails before the fix and passes after. No report: stop old writer, retry fresh while progressing, then gap. BLOCKED costs no repair round: fix the environment.
3. **Integrate serially.** Pause writer; rebase, check the result if the rebase changed it, fast-forward; worker resolves conflicts. Record post-rebase tip, evidence and integration SHA. Unlock dependents only after proof; skip blocked ones, retain work. Before dependents build on risky work (security/data/migrations/concurrency/public API) or weaker worker models' work, review it (`../kstack-review/SKILL.md`, Code). Prove `git merge-base --is-ancestor <worker-tip> <frozen-head>`. Account for started agents, tasks and repairs before freeze.
4. **Verify.** The lead dispatches testers: never the lead, the owner, an author or a descendant of the owner or any author. At frozen head: `git worktree add --detach <path> <sha>`; dispatch `verifiers` (`--index <lane>`). Once per frozen revision, `reviewer` audits (kstack-review) and `verifiers` run required checks and live scenarios (kstack-verify); the lead aggregates, never reruns. Count base defects only if copied, worsened or exposed by the change. Lead records one verdict per round over all testers, against the current base branch tip: `python3 "$LOG" test JOB --pr N --head SHA --base-ref REF --base-sha SHA --tester ID --result PASS|FAIL|BLOCKED --evidence TEXT` (repeat `--tester`; `--pr` needs a logged owner; without it a result authorizes no merge, and a non-PASS voids PASSes at that head). Missing lane: BLOCKED.
5. **Repair.** Owner/worker fixes batched findings. Reuse a verdict only for identical head, base branch, base tip, acceptance and execution conditions with no later invalidating result; after a change, get a fresh one: large or new behavior gets full verification; a small repair/rebase rechecks the diff, gates and affected behavior, reusing only unaffected non-gate evidence. `finish.max_fix_rounds` caps all repairs; exhausted: partial.

## External verification

For a fresh independent round on an existing PR when no registered agent qualifies (e.g. the lead is logged as an author), without a new job or log edits. Only the user, or a separate conductor session not started by the lead, an author or their descendants, may initiate it. It acts as the root, never tests, and picks new IDs:

1. Pin the live PR head, base branch and base tip.
2. `python3 "$LOG" authorize JOB --root ID --origin user|conductor --provenance TEXT --pr N --head SHA --base-ref REF --base-sha SHA --reviewer ID --verifier ID` (repeat `--verifier`). This registers all IDs and voids the PR's earlier proof; never register them with `agent`.
3. For each tester `git worktree add --detach <path> <sha>`; the conductor itself launches them as in Run 4. They start no agents.
4. One verdict per authorization, naming every authorized tester: `python3 "$LOG" external-test JOB --by ROOT --pr N --head SHA --base-ref REF --base-sha SHA --tester ID --result PASS|FAIL|BLOCKED --evidence TEXT` (repeat `--tester`).
5. Hand back to the original PR owner for the normal kstack-finish merge, which spends the PASS.

## PRs and merge

The PR owner is a `workers` agent, never the lead; it publishes; redispatch it to repair or merge. Once numbers exist: `python3 "$LOG" owner JOB --pr N --agent ID` (owner counts as author); record every other contributor, also late: `python3 "$LOG" author JOB --pr N --agent ID`. Only the lead records approval, after the user approves named PRs, for those only: `python3 "$LOG" approve JOB --by ID --pr N` (repeat `--pr`). Proposed work goes in decisions.

Report tasks/SHAs/checks/verdicts, lanes/findings/gaps.
