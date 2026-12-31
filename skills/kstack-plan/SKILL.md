---
name: kstack-plan
description: Plan from code with an optional independent critic.
disable-model-invocation: true
---

# kstack-plan

First: `../kstack/SKILL.md`.

State scope/exclusions. `planner` traces code/data/state/checks; unfamiliar code: `../kstack-understand/SKILL.md`. Lead plans itself only if its model equals the `planner` role model; else dispatch a registered `planner` (`../kstack/references/dispatch.md`). Never self-criticize.

Each task: goal, why, owned files, dependencies, observable acceptance, check command. Couple related edits; parallelize disjoint files only. Include live scenarios/pass criteria, perf targets, non-agent proof; flag state machines/concurrency/retries/math with properties. One task suffices if coupled.

Prototype decidable choices; recommend from evidence. `plan_critic` disabled (`kstack-models show`): skip critique; say so. Else multi-task/risky/unfamiliar plans: fresh `plan_critic` reviews (`../kstack-review/SKILL.md`, plan); revise/recheck until PASS or no new findings. Else skip; say so. Resolve facts from code; ask only untestable preference/product questions. Plan in chat; close only own agents.
