---
name: kstack-setup
description: Configure role models, project checks and delivery recipes.
disable-model-invocation: true
---

# kstack-setup

First: `../kstack/SKILL.md`.

Run `python3 scripts/kstack-doctor` before setup or refresh (use `--source DIR` for a known skills tree, repeat `--root DIR` to select installations). Report findings to the user; never automatically overwrite differences.

User config: `$KSTACK_CONFIG` > `$XDG_CONFIG_HOME/kstack/config.json` > `~/.config/kstack/config.json`. See `references/config.example.json`.

1. `python3 scripts/kstack-models show` shows user defaults only. If missing start from example, permissions false.
2. `harnesses`: any agent CLI: `command`/optional `oneshot` argv with `{model}`/`{effort}`, brief last; optional `models` argv listing ids first, `efforts`, Herdr `kind`. Check --help. `python3 scripts/kstack-models harnesses` lists built-in + configured; user picks per role (default: current); add unlisted.
3. `models`: name → `cli` (harness), exact `model` chosen from `python3 scripts/kstack-models models <harness>` (else docs/ask), `effort` if harness uses it, optional built-in `args`; verify model supports effort. `roles`: planner/plan_critic/workers/reviewer/verifiers/fixer, one preset each; `plan_critic` may be omitted/null to disable; verifiers alone may rotate list by lane, not concurrency cap. Harnesses may differ. Positive nonboolean integers: `execution.max_fails`, `finish.max_fix_rounds`. `allow_merge`/`allow_deploy`: booleans default false. Target/timeout: kstack-finish.
4. User owns choices: change only requested settings; on refresh flag missing requirements only. Show diff, write, `python3 scripts/kstack-models validate --check`. Fix errors; warnings leave availability unverified. Applies to new agents.

Optional `.kstack/project.json`: `base`, `checks`, app-driving `verify` (`references/verify-harness.md`), `finish` overrides. Derive `finish.deployments` from scripts/CI/docs: `name`, `paths` incl. shared/schema/config effects, `depends_on`, `environment`, `mode` (auto/manual), `apply` (manual command or merge trigger), `verify` (delivered revision/environment proof). `finish.deploy_checks` fallback verifies only. Finish preflight, not helper, validates recipes before merge.
