# Dispatch

MODELS = absolute `../../kstack-setup/scripts/kstack-models`. `python3 "$MODELS" validate`; missing: kstack-setup. Run printed argv in assigned checkout. Start brief with role + “read <absolute kstack/SKILL.md> first”. Stdout: workers `task | SHA | files | checks + results | assumptions | problems`, others skill format; all add `problems` (missing files/credentials, silent tool failures) or none.

Skip disabled roles; never substitute another agent. Independent final review (`reviewer`) and verification (`verifiers`) remain required.

`HERDR_ENV=1`:
1. `herdr pane split --current --direction right --cwd <path> --no-focus`
2. `python3 "$MODELS" cmd <role> --herdr <name> --pane <returned-id>`
3. `herdr agent prompt <name> "<brief>"` without --wait; continue independent work.
4. `herdr agent list`; `herdr agent read <name> --source recent-unwrapped --lines 120`. None ready: `herdr agent wait <name> --timeout 120000`, then read.

Collect assignment stdout, not idle/submission. Inspect blockers/timeouts; retry collection, not blind resends/approvals. Missing results = gaps, never report files. Outside Herdr or for kinds it rejects, leave Herdr alone: sequential foreground `python3 "$MODELS" cmd <role> --oneshot`, brief last, no background agents.
