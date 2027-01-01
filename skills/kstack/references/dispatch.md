# Dispatch

MODELS = absolute `../../kstack-setup/scripts/kstack-models`. LOG = absolute `../../kstack-swarm/scripts/kstack-log`. Run printed argv in assigned checkout.

Register in the job log (start one if none, `../../kstack-swarm/SKILL.md`) before starting any new agent ID, child agents included (redispatch: swarm's Log rule): `python3 "$LOG" agent JOB --id ID --parent <starter-ID> --role ROLE --task TEXT` (ROLE: a model role). Exception: external testers are registered by `authorize` (swarm's External verification), never by `agent`.

Brief: role + job, own ID, lead ID, “read <absolute kstack/SKILL.md> first”, goal, why, acceptance, remaining fail/fix rounds and deadline. Stdout: workers/owners `task | SHA | files | checks + results | assumptions | problems`, others skill format.

Cap concurrency by free memory; unknown: serialize.

`HERDR_ENV=1`:
1. `herdr pane split --current --direction right --cwd <path> --no-focus`
2. `python3 "$MODELS" cmd <role> --herdr <name> --pane <returned-id>`; run it.
3. Printed `agent start`: `herdr agent prompt <name> "$BRIEF"` without --wait (`BRIEF` already set, so text stays literal); `herdr agent read <name> --source recent-unwrapped --lines 120`; none ready: `herdr agent wait <name> --timeout 120000`, then read.
4. Printed `pane run` (no `kind`; `herdr agent` cannot see it): track the pane ID; read with `herdr pane read <id> --source recent-unwrapped --lines 120`; wait with `herdr pane wait-output <id> --match TEXT --timeout 120000`. Once the CLI visibly accepts input, send a one-line brief with `herdr pane run <id> "$BRIEF"`, never into an uncertain shell. Echo or old output is not completion. Readiness or completion unprovable: BLOCKED.

Collect assignment stdout, not idle/submission. Inspect blockers/timeouts; retry collection, not blind resends/approvals. Missing results = gaps. Blocked, timed-out or uncertain launch: inspect, then resolve or stop that agent first. Outside Herdr, or if nothing was launched: sequential foreground `python3 "$MODELS" cmd <role> --oneshot`, brief last, no background agents.
