---
name: kstack-cloud
description: Run kstack jobs in hosted cloud agent sessions.
disable-model-invocation: true
---

# kstack-cloud

First: `../kstack/SKILL.md`. Replaces its dispatch reference: no Herdr, role config or local agent CLIs. GitHub is the only handoff: one job, one `kstack/<job>` branch, one PR.

## Conductor (outside the cloud)

Run `scripts/kstack-session` from a trusted, clean checkout of the target on its pushed base branch. Briefs go on stdin; model and effort are the user's choice.

```sh
scripts/kstack-session start --role build --model "$model" --effort "$effort" < brief
scripts/kstack-session send "$session" < answer
scripts/kstack-session read "$session" --turn "$turn"
```

`start` and `send` return a `turn`; pass the latest to `read`, so an older status cannot pass as current. Exit 3 = still working. Each read costs model usage: check the branch and PR on GitHub first, read when they change or go quiet. Exit 4 from `start` or `send` = outcome unknown: look for the session before retrying, or two writers may race.

1. **Brief.** Goal, why, scope, acceptance, checks, base, `kstack/<job>`, consent given. A cloud session has no local files, logins or `.env`; name missing credentials as gaps, never paste them.
2. **Plan.** Large or risky work: `--role plan`, relay the plan, get approval, then `send` it as the build order. Small work starts at build.
3. **Build.** One build session owns the branch. Relay `needs_input` verbatim; never answer for the user.
4. **Review.** Pin the PR head. Start a new session with `--role review` naming PR, base and head; never reuse the builder. FAIL: `send` findings to the builder, then review the new head, within the user's round limit.
5. **Finish.** `../kstack-finish/SKILL.md` from Make green onward, run here: its helpers need GraphQL, which cloud proxies may block. A session status is a claim; confirm head, checks and review from GitHub. Merge needs the user's consent.

## Session (inside the cloud)

The brief names your role and turn.

- `plan`: kstack-plan, read-only. Return the plan and stop.
- `build`: kstack-execute, then push `kstack/<job>` and open or update its PR. Planner, workers and verifiers are fresh subagents; without subagents, do the work yourself and report independent verification as a gap. Never merge, deploy, force-push or touch other branches.
- `review`: kstack-review audit at the pinned head plus kstack-verify for changed behavior. Fetch and check out that SHA detached. Change nothing, push nothing.

Use the host's GitHub tools or REST (`gh api repos/<owner>/<repo>/pulls`) if `gh pr` is refused. Push before every settled return: idle machines are reclaimed. Ask only what the code cannot answer; ask by ending the turn with `needs_input`.

End every turn with one final line, unfenced, using only the fields that apply:

`KSTACK-STATUS {"turn":"<turn>","state":"done|needs_input|partial|blocked","branch":"","head":"","pr":0,"verdict":"PASS|FAIL|BLOCKED","question":""}`
