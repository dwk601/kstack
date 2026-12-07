---
name: kstack-verify
description: Exercise real behavior and return revision-bound outcomes in chat.
disable-model-invocation: true
---

# kstack-verify

First: `../kstack/SKILL.md`.

Pin revision/scenario/pass condition; use project `verify`, `.kstack/verify/` or real e2e/API/CLI recipes from scripts/docs/CI. Isolate checkout/instance/port/data/account; no production data. Launch; ready means first step usable. Read-only doctor confirms ownership/health or BLOCKED.

Drive every mapped feature; compare responses/effects to acceptance. Only project `verify.affected_only=true` allows `paths` selection plus one smoke feature; unknowns run all. Match base/head workloads; absent on base: prove head end state. Shared scratch rules apply.

Return `base/head | PASS/FAIL/BLOCKED | commands | observations | cleanup`. Unrunnable required behavior, wrong driver or inconclusive proof: BLOCKED. Justify N/A. Run teardown; stop only own processes. Standalone success: offer missing recipes (no map: kstack-setup harness). Swarm never edits config.
