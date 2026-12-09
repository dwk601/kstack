---
name: kstack-no-comments
description: Delete unjustified comments and fix the workarounds they excuse.
disable-model-invocation: true
---

# kstack-no-comments

First: `../kstack/SKILL.md`.

Scope: supplied files/diff, else base (default `main`) through working tree.

Why: a comment excusing our code means the code should change.

- KEEP: legal headers, public API contracts, issue/RFC constraints code cannot express, formatter ignores, faulty/pedantic/style-only lint suppressions, surprising third-party/platform/protocol behavior we cannot control, verified live now.
- FIX: surprises in our code, correctness/safety suppressions, warnings/excuses without keep proof (e.g. "do not remove", "fine for now"). Remove the workaround at root (rename/extract/type/restructure, dead path/parameter, real API), then delete; no symptom guards. Design-sized remainder: smallest in-scope fix, refer rest to kstack-plan.
- KILL everything else; doubt kills. Delete, never reword.

Classify from code; trace callers/history for weak claims. Large scope or own code: optionally a fresh read-only nonauthor (`../kstack/references/dispatch.md`) returns `file:line | KEEP/FIX/KILL | symbol | reason`; verify claims.

Own-code constraints (removal/wording/contact): offer cheapest in-scope type/runtime check/test/lint; await approval (unattended: caller preapproval). Approved: encode then delete; otherwise delete and report unenforced to kstack-improve.

Run project checks. Report deletes, proven keeps, fixes, offers/encodings, unenforced constraints and open work.
