---
name: kstack-swarm
description: Implement and verify through a lead with registered workers or PR owners.
disable-model-invocation: true
---

# kstack-swarm

First: `../kstack/SKILL.md`; before dispatch `../kstack/references/dispatch.md`.

Use chat plan or request/code. Lead = the session talking to the user. It owns acceptance, assignments, concurrency and the job log; all coding is delegated.

| Mode | Lead | Implementation | Verification |
|---|---|---|---|
| Normal feature/bug | acceptance, baseline, scope | one worker implements, tests, fixes | independent review and behavior |
| Autopilot-full (on request; needs `HERDR_ENV=1`, else BLOCKED) | approves queue with user; never edits code | one owner per PR using `workers`; builds, fixes, merges only its own PR | separate lead-dispatched testers per PR |
| Large/unusual | measurable done; build the check first; order by risk and dependencies | small verified increments; parallelize only independent ones | prove each piece before dependents, then the integrated result |

Normal and Large/unusual: Stop before publishing. Publish only via `../kstack-finish/SKILL.md`.

## Log

`~/.local/state/kstack/<job>.jsonl`, written only by `scripts/kstack-log` (LOG in dispatch). Lead: `python3 "$LOG" start JOB --lead ID --repo OWNER/REPO` (no `--repo`: local-only, cannot merge). Register every agent with its actual parent before starting it; role is one of the model roles. An agent ID is a logical agent: a redispatched process (repair, merge, one-shot or replacement for a lost one) keeps it once the old process is confirmed stopped, noted by a decision; never re-register. One job per PR: resume its log, never start another; there is no handoff. Record decisions, results and blockers: `python3 "$LOG" decision JOB --by ID --text TEXT`; no secrets or transcripts. Track from `python3 "$LOG" show JOB` plus Git/PR state, not transcripts or status polling. Log identities are assertions, not authentication.

## Run

Large work: take the riskiest ready piece first.

1. **Frame.** Base: request > project > default branch. Record SHA, create `kstack/<job>`, run baseline and record baseline failures; resume without reset. Inventory resources.
2. **Build.** Dispatch `python3 "$MODELS" cmd workers` on own branch/worktree. Brief acceptance, files, checks, base SHA, dependencies; implement, check, commit. No report: stop old writer, retry fresh while progressing, then gap. BLOCKED costs no repair round: fix environment or partial.
3. **Integrate serially.** Pause writer; rebase/check/fast-forward; worker resolves conflicts. Record post-rebase tip, evidence and integration SHA. Unlock dependents only after proof; skip blocked ones, retain work. Extra task review (`../kstack-review/SKILL.md`) only when dependents build on risky work (security/data/migrations/concurrency/public API) or weaker worker models. Prove `git merge-base --is-ancestor <worker-tip> <frozen-head>`; reprove after rewrites or retain refs. Account for started agents, tasks and repairs before freeze; unfinished = partial.
4. **Verify.** The lead dispatches testers: never the lead, the owner, an author or a descendant of the owner or any author. Follow `../kstack-finish/references/efficiency.md`. At frozen head: `git worktree add --detach <path> <sha>`; `python3 "$MODELS" cmd verifiers --index <lane>`. Collect audit (kstack-review), full checks, live behavior (kstack-verify), flagged perf (kstack-perf) and property checks (must fail on a deliberate mutation in a disposable checkout; revert the mutation before removing that worktree; never weaken); nothing flagged: justified N/A. Count base defects only if copied, worsened or exposed by the change. Testers are `reviewer`/`verifiers`. Lead records one verdict per round over all testers, against the current base branch tip: `python3 "$LOG" test JOB --pr N --head SHA --base-ref REF --base-sha SHA --tester ID --result PASS|FAIL|BLOCKED --evidence TEXT` (repeat `--tester`; `--pr` needs a logged owner; without it a result authorizes no merge, and a non-PASS voids PASSes at that head). Missing lane: BLOCKED.
5. **Repair.** Owner/worker fixes batched findings. Testers never fix. Any new head or base tip needs a new verdict. Large or new behavior: full verification again; small repair/rebase: one independent verifier inspects diff, reruns gates and affected scenarios, justifies reuse. Stay within `finish.max_fix_rounds`; exhaustion: partial.

## PRs and merge

The PR owner is a `workers` agent, never the lead; redispatch it to repair or merge. Once numbers exist: `python3 "$LOG" owner JOB --pr N --agent ID` (owner counts as author); record every other contributor, also late: `python3 "$LOG" author JOB --pr N --agent ID`. Only the lead records approval, after the user approves the named PRs: `python3 "$LOG" approve JOB --by ID --pr N` (repeat `--pr`). Named chat approval covers only the named PRs; never expand it. User-config `finish.allow_merge=true` is standing permission. Proposed work goes in decisions. Owners publish and merge via kstack-finish. `merge-pr` runs one merge at a time on this machine; after base advances, reverify remaining PRs.

Report tasks/SHAs/checks/verdicts, lanes/findings/gaps. Completion needs acceptance, required lanes, cleanup/readback.
