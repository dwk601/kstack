---
name: kstack-review
description: Review plans and code independently with evidence.
disable-model-invocation: true
---

# kstack-review

First: `../kstack/SKILL.md`.

Fresh configured nonauthor. Modes:
- Plan: identify chat plan (no SHAs); verify facts/scope/ownership/dependencies/acceptance.
- Task: pin base/head; compare task diff to acceptance, run task checks/lint.
- Audit: frozen head; check un-task-reviewed diffs against acceptance, plus cross-task/integration edits, scope and regressions. Validate gates; probe rather than repeat suites.

Trace callers/data/wire/flags/deps/config/shared state beyond diff. Prove safety from code/runtime; cite repo rules. Check correctness/edges/cause/complexity. Existing feature map missing user-visible change: FAIL.

Flag workaround comments, quick-fix sleeps/timers, lint/type suppressions and deprecated copies only if introduced; inline reason + expiry date + named human approval exempts. Require root fix. For each test: would broken behavior fail and equivalent internals pass? Missing tests fail only for unproven behavior in repo-tested areas.

Return `task/lane | base/head | PASS/FAIL/BLOCKED | checks + evidence`. FAIL only proved issues grouped by cause: severity, file:line, criterion, proof, fix. Missing checks/errors: BLOCKED; style never blocks.
