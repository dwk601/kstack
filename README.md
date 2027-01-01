# kstack

Skills for planning, implementing, verifying and delivering code, in any harness that loads skills. Each role runs on the CLI and model you choose: in [Herdr](https://herdr.dev) panes, else one after another.

## Install

```sh
npx skills add dwk601/kstack -g --skill '*'                # choose harnesses interactively
npx skills add dwk601/kstack -g --skill '*' -a <agent> -y  # or name them
```

Install all skills, since they reference each other. Requires Python 3.8+ (the job log needs POSIX file locks). kstack-finish uses `gh`. Installing never changes your config or permissions.

## Upgrade

Run `python3 skills/kstack-setup/scripts/kstack-doctor` from the new checkout. Retired copies show as `extra-skill`. Review differences, refresh as above, then remove unmodified retired copies for the same agents:

```sh
npx skills remove -g kstack-execute kstack-debug kstack-eval kstack-improve kstack-no-comments kstack-perf kstack-understand -a <agent> -y
```

Keep `-y` when unattended. Old `roles.fixer` and `execution` entries are ignored.

No harness is built in. Define each preset `cli` under `harnesses`; `pi` presets stay as they are:

```json
{
  "harnesses": {
    "pi": {
      "command": ["pi", "--model", "{model}:{effort}"],
      "oneshot": ["pi", "-p", "--no-session", "--model", "{model}:{effort}"],
      "kind": "pi"
    }
  }
}
```

`codex` and `claude` need entries too, with `kind` set to that name and these former shapes:

- `codex -m {model} -c model_reasoning_effort={effort}`; oneshot `codex exec -m …`
- `claude --model {model} --effort {effort}`; oneshot `claude -p --model …`

Their preset `args` used to come before these (before `exec`/`-p`) and now come last, so move position-sensitive ones into both templates. Presets that overrode harness fields need their own harness. Remove `harnesses.<name>.models` and move inline `custom` preset fields to `harnesses.<name>`. A harness without `kind` now uses `herdr pane run` (kind was inferred from the executable). Rerun the doctor and `python3 skills/kstack-setup/scripts/kstack-models validate`.

## Use

Run `kstack-setup` to configure, `kstack <task>` to work and `kstack-finish` to ship, using your agent's own skill syntax.

| Skill | Purpose |
|---|---|
| [kstack](skills/kstack/SKILL.md) | Routing and shared rules |
| [kstack-setup](skills/kstack-setup/SKILL.md) | Choose harnesses, models and delivery defaults |
| [kstack-plan](skills/kstack-plan/SKILL.md) | Plan grounded in the code |
| [kstack-swarm](skills/kstack-swarm/SKILL.md) | Implement and verify (normal, Autopilot-full, large), with a job log |
| [kstack-finish](skills/kstack-finish/SKILL.md) | PR → green → merge → deploy → cleanup |
| [kstack-review](skills/kstack-review/SKILL.md) | Independent review |
| [kstack-verify](skills/kstack-verify/SKILL.md) | Test real behavior |

Config reference: [example](skills/kstack-setup/references/config.example.json).

## Trust

Any process running as you can falsify job-log records or call GitHub directly. GitHub pins the PR head at merge, not the base tip; the base can advance just before or while a merge is queued. External verification's identities and provenance are same-user assertions too, not authentication.

Older kstack installs fail closed on any log in the shared state directory that has the external-verification events, blocking owner assignment and merges of other jobs. Upgrade every reader before the first `authorize`; never edit, move or delete logs to work around it.

## Tests

```sh
python3 -B -m unittest discover -s tests -v
```
