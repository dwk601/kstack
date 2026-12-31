# Cleanup

Use creation/adoption inventory, not newly observed tips. Remote: job/remote/ref/SHA push proof or explicit adoption. Legacy: prior proof or user-bounded repo/resources/ownership, never Projects-wide. Ownership alone proves neither integration nor content safety.

Source deletion only after confirmed merge + target gates. Preserve base/shared/unmerged/unrelated resources. Recheck delivery/integration/fix/follow-up tip→verified PR→merge; workers need reviewed-tip ancestry in frozen delivery head. `--via-head SHA --pr N`: MERGED, head=SHA, merge on fetched base. Reprove after rewrites; retain advanced/unintegrated refs/unique commits. Detached verifier: match recorded SHA.

Quiesce writers; realpath paths. Use `../scripts/kstack-git` (relative to this reference):
1. At creation `kstack-git scratch-digest --path PATH`; every settled return `kstack-git delete-scratch --path PATH --root ROOT --expect DIGEST` with recorded digest; verify absence.
2. `kstack-git delete-remote-branch`.
3. `kstack-git remove-worktree --expect-head SHA` for disposable worktrees.
4. `kstack-git delete-local-branch --config-digest DIGEST` with recorded config digest; absent ref with remaining config: retain.
5. `kstack-git sync-local` last, on the clean base only.

Only done/absent counts as cleaned. Failed/uncertain: retain, partial. Report delivery/cleanup/sync separately.
