# kstack

Coding-agent skills for planning, implementation, verification and delivery. They work in any harness that loads skills. Each role runs on the agent CLI and model you choose. In [Herdr](https://herdr.dev), roles run in separate panes. Elsewhere they run one after another.

## Install

```sh
npx skills add dwk601/kstack -g --skill '*'                # choose harnesses interactively
npx skills add dwk601/kstack -g --skill '*' -a <agent> -y  # or name them
```

Install all skills, since they reference each other. Requires Python 3. kstack-finish uses `gh`. Installing never changes your config or permissions.

Before refreshing, run `python3 skills/kstack-setup/scripts/kstack-doctor` from the checkout. It compares installed copies and links without writing (`--json` for structured results). Review differences before replacing anything.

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
| [kstack-finish](skills/kstack-finish/SKILL.md) | PR → green → merge → deploy → cleanup. `kstack-watch` polls pinned revisions read-only within a deadline. READY is evidence, not permission. |
| [kstack-cloud](skills/kstack-cloud/SKILL.md) | Run a job in hosted Claude Code sessions: build and review in separate sessions, hand off through one GitHub branch and PR. `kstack-session` starts, messages and reads them. |
| [kstack-understand](skills/kstack-understand/SKILL.md) | Explain code |
| [kstack-debug](skills/kstack-debug/SKILL.md) | Reproduce symptoms and compare existing fixes in disposable clones with `kstack-repro` |
| [kstack-review](skills/kstack-review/SKILL.md) | Independent review |
| [kstack-verify](skills/kstack-verify/SKILL.md) | Test real behavior |
| [kstack-perf](skills/kstack-perf/SKILL.md) | Measure performance |
| [kstack-improve](skills/kstack-improve/SKILL.md) | Prevent repeated mistakes or replace redundant instructions with checks |
| [kstack-eval](skills/kstack-eval/SKILL.md) | Run blinded regression cases across skill revisions with `kstack-compare` |
| [kstack-no-comments](skills/kstack-no-comments/SKILL.md) | Remove unneeded comments |

## Configuration

See [kstack-setup](skills/kstack-setup/SKILL.md) and the [config example](skills/kstack-setup/references/config.example.json). Built-in harnesses are `pi`, `codex` and `claude`, and you can add any agent CLI under `harnesses`. Merge and deploy require permissions you grant in your own config. See also [cleanup safeguards](skills/kstack-finish/references/cleanup.md) and [CI efficiency](skills/kstack-finish/references/efficiency.md).

`plan_critic` is opt-in. Omit it or set it to `null` to skip plan critique. Independent final review and verification are still required.

```sh
python3 skills/kstack-setup/scripts/kstack-models harnesses
python3 skills/kstack-setup/scripts/kstack-models validate --check
```

## Tests

```sh
python3 -B -m unittest discover -s tests -v
```
