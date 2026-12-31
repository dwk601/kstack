---
name: kstack-verify
description: Exercise real behavior and return revision-bound outcomes in chat.
disable-model-invocation: true
---

# kstack-verify

First: `../kstack/SKILL.md`.

Pin revision, scenario and pass condition. Use real e2e/API/CLI checks from scripts/docs/CI. Isolate checkout, instance, port and data. Confirm readiness; no production data.

Exercise acceptance scenarios and compare observed effects. For performance targets, match base/head workloads; new behavior uses the head budget.

Return `base/head | PASS/FAIL/BLOCKED | commands | observations | cleanup`. Unrunnable required behavior, wrong driver or inconclusive proof: BLOCKED. Justify N/A. Run teardown; stop only own processes.
