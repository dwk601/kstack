# Dispatch

MODELS = absolute `../../kstack-setup/scripts/kstack-models`. LOG = absolute `../../kstack-swarm/scripts/kstack-log`. Run printed argv in assigned checkout.

Register in the job log (start one if none, `../../kstack-swarm/SKILL.md`) before starting any agent, child agents included (redispatching a registered ID: add a decision, not a registration): `python3 "$LOG" agent JOB --id ID --parent <starter-ID> --role ROLE --task TEXT`.

Brief: role + job, own ID, lead ID, “read <absolute kstack/SKILL.md> first”, goal, why, acceptance, remaining fail/fix rounds and deadline. Stdout: workers/owners `task | SHA | files | checks + results | assumptions | problems`, others skill format; report blockers.

Cap concurrency by free memory; unknown: serialize. Skip disabled plan_critic.

`HERDR_ENV=1` (required only for Autopilot-full):
1. `herdr pane split --current --direction right --cwd <path> --no-focus`
2. `python3 "$MODELS" cmd <role> --herdr <name> --pane <returned-id>`; run it.
3. Printed `agent start`: `herdr agent prompt <name> "<brief>"` without --wait; `herdr agent read <name> --source recent-unwrapped --lines 120`; none ready: `herdr agent wait <name> --timeout 120000`, then read.
4. Printed `pane run` (no `kind`; `herdr agent` commands will not find it): track the pane ID. Read with `herdr pane read <id> --source recent-unwrapped --lines 120`; wait with `herdr pane wait-output <id> --match TEXT --timeout 120000`. Once the CLI visibly accepts input, send a one-line brief with `herdr pane run <id> "<brief>"`, never into an uncertain shell. Echo or old output is not completion. Readiness or completion unprovable: BLOCKED.

Collect assignment stdout, not idle/submission. Inspect blockers/timeouts; retry collection, not blind resends/approvals. Missing results = gaps, never report files. Outside Herdr or if it rejects the launch: sequential foreground `python3 "$MODELS" cmd <role> --oneshot`, brief last, no background agents.
