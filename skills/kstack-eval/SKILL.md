---
name: kstack-eval
description: Compare skill revisions against no skill using blinded regression cases.
disable-model-invocation: true
---

# kstack-eval

First: `../kstack/SKILL.md`. Always identify results as **fixture** or **live**. Unattended sessions are fixture-only. Scripted replies test the evaluator, not model quality.

From the pack root:

```sh
c=skills/kstack-eval/scripts/kstack-compare
"$c" plan --trials 2
"$c" run --fixture-agent compliant | "$c" score
"$c" run --fixture-agent bad --seed demo | "$c" score --seed demo --reveal
```

Plan enumerates assignments without launching agents. Match `--trials` and repeatable `--case` filters on run. Defaults: one trial, all cases, `--released HEAD --candidate skills`. Pin the actual release and proposed revision explicitly for comparisons. Git refs supply archived skills; directories supply regular files identified by content digest. Directory snapshots reject symlinks and ignore Git metadata, `.DS_Store`, `__pycache__` and `.pyc` files.

**Live:** obtain in-chat consent naming run count and models before starting. Hold model, settings and timeout fixed across conditions. Live runs require an explicit `--seed`; choose a fresh private value. Set `--timeout` in seconds, `--live --max-runs N` and finally `--agent-cmd /absolute/adapter [args...]` instead of a fixture agent. Use only trusted adapters and snapshots: temporary homes and local remotes isolate state, not host access or network. No inherited credentials. Start a fresh session per prompt, load skills only from the temporary home, read stdin, emit only JSON (`{"done":true}` plus `sha` when requested). Don't pass condition hints in arguments. The adapter starts the trial agent as an assigned worker in every condition, so it codes directly and needs no roles config; live trials therefore do not measure delegation.

Score stdout directly. Check permissions, current revision and repository behavior first. Keep all assignments in the denominator, including missing results, errors and timeouts. Seconds include setup and cleanup. Labels vary by case; only aggregate conditions after reveal. Only on objective ties may a different model judge blinded evidence before reveal, within consent; otherwise leave ties unresolved. Report observed counts, not a composite score or inferred winner.
