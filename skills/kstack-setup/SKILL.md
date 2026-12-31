---
name: kstack-setup
description: Configure role models and delivery defaults.
disable-model-invocation: true
---

# kstack-setup

First: `../kstack/SKILL.md`.

Run `python3 scripts/kstack-doctor` before setup or refresh (use `--source DIR` for a known skills tree, repeat `--root DIR` to select installations). Report findings to the user; never automatically overwrite differences. A refresh keeps retired skills (`extra-skill`); remove them only with user authorization.

User config: `$KSTACK_CONFIG` > `$XDG_CONFIG_HOME/kstack/config.json` > `~/.config/kstack/config.json`. See `references/config.example.json`.

1. `python3 scripts/kstack-models show` shows user defaults only. If missing start from example, permissions false.
2. `harnesses`: any agent CLI (none built in): `command`/optional `oneshot` argv with `{model}`/`{effort}`, brief appended last; optional allowed `efforts`; Herdr `kind` only when Herdr should start its own executable for that kind. Check --help.
3. `models`: name → `cli` (harness), exact `model` ID the user picks from the CLI's docs, `effort` if the harness uses it, optional `args` appended verbatim. `roles`: planner/plan_critic/workers/reviewer/verifiers, one preset each (default: current); PR owners use `workers`; `plan_critic` may be omitted/null to disable; verifiers alone may rotate list by lane, not concurrency cap. Target/timeout: kstack-finish.
4. User owns choices: change only requested settings; on refresh flag missing requirements only. Show diff, write, `python3 scripts/kstack-models validate` (structure only, not model availability). Fix errors. Applies to new agents.
