# kstack

Coding-agent skills for planning, implementation, verification and delivery. They work in any harness that loads skills. Each role runs on the agent CLI and model you choose. In [Herdr](https://herdr.dev), roles run in separate panes. Elsewhere they run one after another.

A lead (your session) delegates to workers or PR owners:

- **Normal:** one worker implements; independent review and verification follow.
- **Autopilot-full** (Herdr only): one owner per PR, separate testers per PR, the lead never edits code.
- **Large/unusual:** small increments, each proven before its dependents.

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

No harness is built in anymore. Define every `cli` your presets use under `harnesses`; presets stay as they are. For `pi`:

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

`codex` and `claude` need entries too. Preset `args` now come last, so put flags that must precede them in the template. Also remove `harnesses.<name>.models`, move inline `custom` preset fields to `harnesses.<name>`, and note that a harness without `kind` now uses `herdr pane run` (kind was inferred from the executable). Then rerun the doctor and `python3 skills/kstack-setup/scripts/kstack-models validate`.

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
| [kstack-setup](skills/kstack-setup/SKILL.md) | Choose harnesses, models and delivery defaults |
| [kstack-plan](skills/kstack-plan/SKILL.md) | Plan grounded in the code |
| [kstack-swarm](skills/kstack-swarm/SKILL.md) | Lead, workers and PR owners implement and verify; `kstack-log` records the job |
| [kstack-finish](skills/kstack-finish/SKILL.md) | PR → green → merge → deploy → cleanup. `kstack-watch` polls pinned revisions read-only within a deadline. READY is evidence, not permission. |
| [kstack-review](skills/kstack-review/SKILL.md) | Independent review |
| [kstack-verify](skills/kstack-verify/SKILL.md) | Test real behavior |

## Configuration

See [kstack-setup](skills/kstack-setup/SKILL.md) and the [config example](skills/kstack-setup/references/config.example.json). Add any agent CLI under `harnesses`; nothing is built in. Deploy requires permission you grant in your own config or chat. A merge requires your config's `finish.allow_merge` or your chat approval of named PRs, logged by the lead. See also [cleanup safeguards](skills/kstack-finish/references/cleanup.md).

`plan_critic` is opt-in. Omit it or set it to `null` to skip plan critique. Independent final review and verification are still required.

## Job log and merge gate

The lead keeps one append-only log per job in `~/.local/state/kstack/<job>.jsonl`. One job owns each PR, and merges run one at a time on this machine. `kstack-git merge-pr` merges only for the PR's logged owner, with permission, and when the latest logged test is a PASS from independent testers at the current head, base branch and base tip.

Agent identities, parentage, authorship, approval and evidence are **assertions in this log, not authenticated by GitHub**. Agents share one GitHub login, so any process running as you can falsify records or call GitHub directly. GitHub pins the PR head at merge, not the base tip; the base can advance just before or while a merge is queued.

## Tests

```sh
python3 -B -m unittest discover -s tests -v
```
