---
name: kstack-no-comments
description: Delete unjustified comments and fix the workarounds they excuse.
disable-model-invocation: true
---

# kstack-no-comments

First: `../kstack/SKILL.md`.

Scope: supplied files/diff, else base (default `main`) through working tree.

1. Read `../kstack/references/dispatch.md`. Fresh configured read-only nonauthor reviews scope against these lists: `file:line | KILL/KEEP/MUST KILL | symbol | reason`.
   - KEEP only legal headers, public API contracts, issue/RFC constraints code cannot express, formatter ignores, faulty/pedantic/style-only lint suppressions, or surprising third-party library/platform/vendor/protocol behavior we cannot control, verified live now.
   - MUST KILL surprises in our code, correctness/safety suppressions, or warnings/long excuses without keep proof (e.g. IMPORTANT, do not remove, fine for now). Name symbol to rename/extract/type/restructure. KILL all else; doubt kills.
2. Check against code. Reject out-of-scope flags, kills on keep list, refuted MUST KILL reasons. Trace callers/history for weak claims. Ambiguous kills stand; ambiguous/refuted keeps die. Rejected report: rerun naming failure; repeated failure BLOCKED.
3. Delete kills, never reword. For MUST KILL remove named workaround at root (dead path/parameter, real API, rename); no symptom guards. Design/out-of-scope remainder: smallest in-scope fix, refer rest to kstack-plan.
4. Own-code constraints (removal/wording/contact): offer cheapest in-scope type/runtime check/test/lint; await approval (unattended: caller preapproval). If approved encode then delete; otherwise delete and report unenforced to kstack-improve.
5. Run project checks. Report deletes, proven keeps, reruns, fixes, offers/encodings, unenforced constraints and open work.
