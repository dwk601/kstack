---
name: kstack-setup
description: Configure role models, project checks and delivery recipes.
disable-model-invocation: true
---

# kstack-setup

First: `../kstack/SKILL.md`.

User config: `$KSTACK_CONFIG` > `$XDG_CONFIG_HOME/kstack/config.json` > `~/.config/kstack/config.json`. See `references/config.example.json`.

1. `python3 scripts/kstack-models show` shows user defaults only. If missing start from example, permissions false.
2. `models`: name → `cli`, exact `model`, `effort`, optional `args`. Discover via `pi --list-models`, Codex `model_catalog_json` in `~/.codex/config.toml` (else ask), Claude/custom CLI/docs. Verify model supports effort (Claude low/medium/high/xhigh/max). Custom: interactive `command`/noninteractive `oneshot` argv with `{model}`/`{effort}`, brief last. Flags in templates not `args`; check --help. `kind` overrides Herdr kind (default command[0]).
3. `roles`: planner/plan_critic/workers/reviewer/verifiers/fixer, one preset each; verifiers alone may rotate list by lane, not concurrency cap. CLIs may differ. Positive nonboolean integers: `execution.max_fails`, `finish.max_fix_rounds`. `allow_merge`/`allow_deploy`: booleans default false. Target/timeout: kstack-finish.
4. User owns choices: change only requested settings; on refresh flag missing requirements only. Show diff, write, `python3 scripts/kstack-models validate --check`. Fix errors; warnings leave availability unverified (incl. Claude/custom models/flags). Applies to new agents.

Optional `.kstack/project.json`: `base`, `checks`, app-driving `verify` (`references/verify-harness.md`), `finish` overrides. Derive `finish.deployments` from scripts/CI/docs: `name`, `paths` incl. shared/schema/config effects, `depends_on`, `environment`, `mode` (auto/manual), `apply` (manual command or merge trigger), `verify` (delivered revision/environment proof). `finish.deploy_checks` fallback verifies only. Finish preflight, not helper, validates recipes before merge.

Reinstall local edits: `npx skills add ./kstack`; never override targets or user permissions.
