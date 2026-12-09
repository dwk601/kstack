# kstack

Explicit coding-agent skills for planning, reviewed implementation, verification and delivery. Works in any harness that loads skills. Each role runs on the harness (agent CLI) and model you choose; in [Herdr](https://herdr.dev) roles run in separate panes, elsewhere sequentially in the foreground. Missing agents leave verification gaps.

## Install

```sh
npx skills add dwk601/kstack -g --skill '*'            # pick your harnesses interactively
npx skills add dwk601/kstack -g --skill '*' -a <agent> -y  # or name them: -a opencode -a gemini-cli ...
npx skills update -g
npx skills list -g
```

Install all 12 skills for sibling references. Requires Python 3; kstack-finish uses `gh` for GitHub. Reinstall local edits with `npx skills add ./kstack`. Installing never changes user config; reinstalling never overrides targets or user-owned permissions. Existing pr-green targets still stop before merge; choosing `complete` does not grant permission.

## Use

Invoke skills by exact name with your harness's skill syntax: configure with `kstack-setup`, run `kstack <task>`, ship with `kstack-finish`. For example:

| Agent | Configure | Task | Ship |
|---|---|---|---|
| Claude Code | `/kstack-setup` | `/kstack <task>` | `/kstack-finish` |
| Codex | `$kstack-setup` | `$kstack <task>` | `$kstack-finish` |
| Pi | `/skill:kstack-setup` | `/skill:kstack <task>` | `/skill:kstack-finish` |
| Others | per harness docs | `kstack <task>` | `kstack-finish` |

Frontmatter and `agents/openai.yaml` disable implicit invocation where supported.

| Skill | Purpose |
|---|---|
| [kstack](skills/kstack/SKILL.md) | Routing and shared rules |
| [kstack-setup](skills/kstack-setup/SKILL.md) | Role harnesses/models, checks and delivery recipes |
| [kstack-plan](skills/kstack-plan/SKILL.md) | Code-grounded plan; independent critic for multi-task/risky plans |
| [kstack-execute](skills/kstack-execute/SKILL.md) | Implementation, integration and independent verification; no publishing |
| [kstack-finish](skills/kstack-finish/SKILL.md) | PR → fix red → green → merge → deploy → cleanup → local sync/rebase |
| [kstack-understand](skills/kstack-understand/SKILL.md) | Explain code |
| [kstack-debug](skills/kstack-debug/SKILL.md) | Runtime-backed diagnosis |
| [kstack-review](skills/kstack-review/SKILL.md) | Independent evidence-backed review |
| [kstack-verify](skills/kstack-verify/SKILL.md) | Exercise real behavior at known revisions |
| [kstack-perf](skills/kstack-perf/SKILL.md) | Measure bottlenecks and gains |
| [kstack-improve](skills/kstack-improve/SKILL.md) | Prevent recurring mistakes |
| [kstack-no-comments](skills/kstack-no-comments/SKILL.md) | Delete unjustified comments; fix the workarounds they excuse |

Diagnosis/explanation are read-only. Changes use kstack-plan → kstack-execute; shipping is a separate kstack-finish invocation.

## Configuration and safety

See [kstack-setup](skills/kstack-setup/SKILL.md) and its [config example](skills/kstack-setup/references/config.example.json). Each role preset names a harness: built-in `pi`, `codex`, `claude`, or any agent CLI you add under `harnesses` with `command`/`oneshot` argv templates (`{model}`, `{effort}`), an optional `models` listing command, allowed `efforts` and a Herdr `kind`. Models are chosen from, and validated against, the selected harness's own catalog. Harness/model choices and permissions remain user-owned. Map features with the [verification harness](skills/kstack-setup/references/verify-harness.md).

```sh
python3 skills/kstack-setup/scripts/kstack-models harnesses        # built-in + configured harnesses
python3 skills/kstack-setup/scripts/kstack-models models opencode  # models of one harness
python3 skills/kstack-setup/scripts/kstack-models show
python3 skills/kstack-setup/scripts/kstack-models validate --check
```

kstack-finish defaults to `complete`: verified merge, postmerge gates and delivery of every affected app. Permissions, real recipes and evidence are required; missing requirements block. `finish.deploy_checks` verifies delivery but is not an apply recipe.

Results/inventory stay in chat/stdout, not saved run artifacts. Every settled return cleans safe owned temporary resources. Source cleanup waits for merge and target gates; unmerged/unrelated/uncertain work is preserved. [Cleanup safeguards](skills/kstack-finish/references/cleanup.md) pair ownership judgment with the tested, stateless `kstack-git` script for Git, scratch and sync mechanics. Partial cleanup is not overall completion.

## Optional CI efficiency work

The [CI article by Owen Gretzinger](https://x.com/owengretzinger/status/2116291924219060319) informs these recommendations. Its reported speedups are not measurements of this pack. Verification reuse and scheduling rules live in [the shared finish reference](skills/kstack-finish/references/efficiency.md).

Report bottlenecks during delivery; do not automatically change CI. With approval, use kstack-perf to measure queue, setup and execution time, cold/warm caches, CPU, memory and cost, then use kstack-plan and kstack-execute for changes. No paid or larger runners or other cost increases without explicit consent. Run independent lint, typecheck, build and test jobs concurrently within the available CPU and memory budget. Match aggregate task and test-worker concurrency to the machine, and isolate stateful jobs.

Consider compatible main-branch cache seeds keyed by lockfile, toolchain and platform; untrusted PRs must not write trusted caches. A cache is never verification evidence. Reuse initialization only after isolation/reset tests, and adopt faster tools only after benchmarking equivalent checks. Use blobless rather than shallow clones when ancestry is needed. Cancel only owned superseded PR runs for stale heads, never main, postmerge or shared runs.

Affected checks need a proven dependency selector covering shared code, config, lockfiles, toolchains and CI, failing closed on unknowns, missing history or errors. Full required gates at head remain mandatory, with full main/nightly safety nets. Enforce a fast pre-push hook without bypass or `--no-verify`.

## Prompt design and tests

Skills use direct steps, explicit scope/completion, real checks and shared rules without repeated instructions. Following [Unhobbling agent harnesses](https://claude.dev/blog/unhobbling-agent-harnesses/), they give goals and reasons rather than rituals: one independent completion check instead of per-step review, delegation only for independent proof or parallel work, real limits in briefs, and a `problems` field in agent reports. Based on Claude's [prompt overview](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/overview) and guides for [Fable 5.1](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1), [Opus 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5) and [Sonnet 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-5). These are prompt-design references, not model defaults.

```sh
python3 -B -m unittest discover -s tests -v
```

Tests cover pack structure/links, size budgets, harness/model commands and `kstack-git` behavior in temporary repositories with a file:// remote and fake `gh` API. They do not prove live GitHub merging/deployment, model quality, performance or end-to-end Herdr behavior.
