---
name: kstack-perf
description: Measure bottlenecks and verify performance gains.
disable-model-invocation: true
---

# kstack-perf

First: `../kstack/SKILL.md`.

Set realistic workload/target; repeat production-mode baseline, verifying output and actual work. Profile/trace limiter outside timed runs. Measure/verify only: no edits. Otherwise skip/reuse/reduce/defer/batch before parallelizing or accelerating; stop at target.

Alternate base/head, same build/data/load; feature absent on base: absolute head budget. Noise ≠ speedup. Report SHAs, limiter proof, medians/ranges/count/delta and changed step’s share (end-to-end gain ceiling).
