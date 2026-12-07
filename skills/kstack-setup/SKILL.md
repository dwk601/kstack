---
name: kstack-setup
description: Configure role models, project checks and delivery recipes.
disable-model-invocation: true
---

# kstack-setup

Shared rules: read `../kstack/SKILL.md` first.

## User config

Config precedence: `$KSTACK_CONFIG`, `$XDG_CONFIG_HOME/kstack/config.json`, `~/.config/kstack/config.json`. See `references/config.example.json`.

- `harnesses`: any agent CLI: `command`/optional `oneshot` argv templates with `{model}`/`{effort}`, brief last; optional `models` argv listing ids first, `efforts`, Herdr `kind`. Verify flags via --help.
- `models`: presets: `cli` (pi/codex/claude or harness), exact `model`, `effort` if harness uses it, optional built-in `args`.
- `roles`: planner, plan_critic, workers, reviewer, verifiers, fixer. One preset each; verifiers alone accepts a list, rotated across lanes, not a concurrency cap. Harnesses may differ.
- `execution.max_fails`/`finish.max_fix_rounds`: positive nonboolean integers. `allow_merge`/`allow_deploy`: JSON booleans, default false. kstack-finish defines target/timeout.

1. `python3 scripts/kstack-models show`: user defaults, not project/request overrides. Missing config: example, permissions false.
2. `python3 scripts/kstack-models harnesses`; user picks harness per role (default: current). Unlisted: add to `harnesses`.
3. Pick models only from that harness: `python3 scripts/kstack-models models <harness>`; else docs/ask. Validate supported effort per model; keep choices user-owned.
4. Change requested settings only; preserve choices on refresh; flag only missing required settings. Show diff, write, run `python3 scripts/kstack-models validate --check`. Fix errors; warnings leave availability unverified. Changes affect new agents.

## Project config

Optional `.kstack/project.json`: `base`, `checks`, real app-driving `verify`, `finish` overrides. See `references/verify-harness.md`.

`finish.deployments` uses real scripts/CI/docs, not guesses:
- `name`, `paths`: component/affected paths, including shared/schema/config effects.
- `depends_on`, `environment`: prerequisites/destination.
- `mode`: `auto`/`manual`; `apply`: manual command or identified merge-triggered recipe.
- `verify`: delivered revision/environment evidence.

`finish.deploy_checks`: verification evidence fallback, not an apply recipe. Helper doesn't validate project recipes; kstack-finish preflight does before merge.

pr-green/`complete` select targets; reinstalling never overrides targets or user-owned permissions.
