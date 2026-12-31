---
name: kstack-verify
description: Exercise real behavior and return revision-bound outcomes in chat.
disable-model-invocation: true
---

# kstack-verify

First: `../kstack/SKILL.md`.

Pin revision, scenarios and pass conditions. In an isolated checkout, instance, port and data (no production data), confirm readiness, run required commands from scripts/docs/CI and compare observed acceptance effects via real e2e/API/CLI (syntax/startup alone insufficient; never weaken checks). Cover identified performance and property targets: match base/head workloads; new behavior uses the head budget.

Return `base/head | PASS/FAIL/BLOCKED | commands | observations | cleanup`. Unrunnable required behavior, wrong driver or inconclusive proof: BLOCKED. Justify N/A. Run teardown; stop only own processes.
