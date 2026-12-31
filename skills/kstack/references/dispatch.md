# Dispatch

MODELS = absolute `../../kstack-setup/scripts/kstack-models`. LOG = absolute `../../kstack-swarm/scripts/kstack-log`. `python3 "$MODELS" validate`. Run printed argv in assigned checkout.

Register in the job log (start one if none, `../../kstack-swarm/SKILL.md`) before starting any agent, child agents included (redispatching a registered ID: add a decision, not a registration): `python3 "$LOG" agent JOB --id ID --parent <starter-ID> --role ROLE --task TEXT`.

Start brief with role + job, own ID, lead ID + “read <absolute kstack/SKILL.md> first”. Stdout: workers/owners `task | SHA | files | checks + results | assumptions | problems`, others skill format; all add `problems` (missing files/credentials, silent tool failures) or none.

Cap concurrency by free memory; unknown: serialize. Skip disabled roles; never substitute another agent. Independent final review (`reviewer`) and verification (`verifiers`) remain required.

`HERDR_ENV=1` (required only for Autopilot-full):
1. `herdr pane split --current --direction right --cwd <path> --no-focus`
2. `python3 "$MODELS" cmd <role> --herdr <name> --pane <returned-id>`
3. `herdr agent prompt <name> "<brief>"` without --wait; continue independent work.
4. `herdr agent list`; `herdr agent read <name> --source recent-unwrapped --lines 120`. None ready: `herdr agent wait <name> --timeout 120000`, then read.

Collect assignment stdout, not idle/submission. Inspect blockers/timeouts; retry collection, not blind resends/approvals. Missing results = gaps, never report files. Outside Herdr or for kinds it rejects, leave Herdr alone: sequential foreground `python3 "$MODELS" cmd <role> --oneshot`, brief last, no background agents.
