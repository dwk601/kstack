---
name: kstack-review
description: Review plans and code independently with evidence.
disable-model-invocation: true
---

# kstack-review

First: `../kstack/SKILL.md`.

Fresh configured nonauthor. Modes:
- Plan: identify chat plan (no SHAs); verify facts/scope/ownership/dependencies/acceptance.
- Code: frozen base/head; inspect diff against acceptance, integration/cross-task edits, safety, scope, regressions and supplied evidence; investigate only concrete concerns. Runtime proof is kstack-verify's.

Trace callers/data/wire/flags/deps/config/shared state beyond diff. Prove safety from code/runtime; cite repo rules. Check correctness/edges/cause/complexity.

Flag introduced workarounds that mask defects. For each test: would broken behavior fail and equivalent internals pass? Missing tests fail only for unproven behavior in repo-tested areas.

Return `task/lane | base/head | PASS/FAIL/BLOCKED | evidence`. FAIL only proved issues grouped by cause: severity, file:line, criterion, proof, fix. Missing inputs or review errors: BLOCKED; style never blocks.
