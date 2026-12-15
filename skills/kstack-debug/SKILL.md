---
name: kstack-debug
description: Reproduce bugs; fix evidenced causes.
disable-model-invocation: true
---

# kstack-debug

First: `../kstack/SKILL.md`.

Reproduce on failing UI/CLI/API/job; name inaccessible surfaces. Diagnosis only: no edits/instrumentation, stop at evidenced cause.

## Check for an existing fix

After reproducing, search `gh pr list --state all --search '…'`, `git log -S'…'` and `git log --grep='…'`. Require a concrete PR head or commit addressing the failing path; titles alone aren't evidence. For squash merges compare the merge SHA against its parent; for open PRs compare the head against its merge-base with the target branch.

From the repo, point REPRO at this skill's `scripts/kstack-repro`:

```sh
"$REPRO" compare --baseline "$BEFORE" --candidate "$AFTER" --base "$TARGET" \
  --repro "symptom=$PROBE" --repeat 2 --timeout 60
```

Use trusted, repeatable, self-contained probes only: disposable shared clones aren't a sandbox. Repeat `--repro` for related cases. Each side reuses its clone across repeats and cases, so probes must clean up their own writes. Return 0 for absent, 1 only for the observed symptom, anything else for setup or test errors. Report pinned revisions, artifact and case results. INCONCLUSIVE (3): resolve missing baseline, instability or untestable cases before claiming a fix; invocation/Git errors (2) are blockers.

ALREADY_FIXED or IN_PROGRESS: report evidence and stop without a patch. PARTIAL or STILL_REPRODUCIBLE: report remaining cases; route requested follow-up through kstack-plan on your own branch. Never edit or push to someone else's PR or open a competing PR.

## Diagnose

Probe competing causes to the first wrong decision (logs/bisect/debugger). Two failed fixes: test premise directly. Hard-won deciding fact: propose cheap always-on signal.

If fixing, correct producer and matching in-scope faults; revert disproved experiments. No masking via guards/retries/swallowed errors/clamps/discards unless state is legitimate. Report symptom, cause evidence, original repro and focused regressions failing before/passing after.
