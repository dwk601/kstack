# kstack

Coding-agent skills for planning, implementation, verification and delivery. They work in any harness that loads skills. Each role runs on the agent CLI and model you choose. In [Herdr](https://herdr.dev), roles run in separate panes. Elsewhere they run one after another.

## Install

```sh
npx skills add dwk601/kstack -g --skill '*'                # choose harnesses interactively
npx skills add dwk601/kstack -g --skill '*' -a <agent> -y  # or name them
```

Install all skills, since they reference each other. Requires Python 3. kstack-finish uses `gh`. Installing never changes your config or permissions.

## Use

Configure with `kstack-setup`, run `kstack <task>`, ship with `kstack-finish`, using your harness's skill syntax:

| Agent | Configure | Task | Ship |
|---|---|---|---|
| Claude Code | `/kstack-setup` | `/kstack <task>` | `/kstack-finish` |
| Codex | `$kstack-setup` | `$kstack <task>` | `$kstack-finish` |
| Pi | `/skill:kstack-setup` | `/skill:kstack <task>` | `/skill:kstack-finish` |

| Skill | Purpose |
|---|---|
| [kstack](skills/kstack/SKILL.md) | Routing and shared rules |
| [kstack-setup](skills/kstack-setup/SKILL.md) | Choose harnesses, models, checks and delivery recipes |
| [kstack-plan](skills/kstack-plan/SKILL.md) | Plan grounded in the code |
| [kstack-execute](skills/kstack-execute/SKILL.md) | Implement and verify, without publishing |
| [kstack-finish](skills/kstack-finish/SKILL.md) | PR → green → merge → deploy → cleanup |
| [kstack-understand](skills/kstack-understand/SKILL.md) | Explain code |
| [kstack-debug](skills/kstack-debug/SKILL.md) | Diagnose with runtime evidence |
| [kstack-review](skills/kstack-review/SKILL.md) | Independent review |
| [kstack-verify](skills/kstack-verify/SKILL.md) | Test real behavior |
| [kstack-perf](skills/kstack-perf/SKILL.md) | Measure performance |
| [kstack-improve](skills/kstack-improve/SKILL.md) | Prevent repeated mistakes |
| [kstack-eval](skills/kstack-eval/SKILL.md) | Compare skill revisions with blinded regression cases |
| [kstack-no-comments](skills/kstack-no-comments/SKILL.md) | Remove unneeded comments |

## Configuration

See [kstack-setup](skills/kstack-setup/SKILL.md) and the [config example](skills/kstack-setup/references/config.example.json). Built-in harnesses are `pi`, `codex` and `claude`, and you can add any agent CLI under `harnesses`. Merge and deploy require permissions you grant in your own config. See also [cleanup safeguards](skills/kstack-finish/references/cleanup.md) and [CI efficiency](skills/kstack-finish/references/efficiency.md).

```sh
python3 skills/kstack-setup/scripts/kstack-models harnesses
python3 skills/kstack-setup/scripts/kstack-models validate --check
```

## Tests

```sh
python3 -B -m unittest discover -s tests -v
```
