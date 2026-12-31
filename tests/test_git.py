"""Offline script scenarios: isolated Git, file:// remotes and a fixture gh API."""
import contextlib
import fcntl
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    import resource
except ImportError:
    resource = None

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/kstack-finish/scripts/kstack-git"
LOG = ROOT / "skills/kstack-swarm/scripts/kstack-log"


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


kg, kl = load("kstack_git", SCRIPT), load("kstack_log", LOG)


@unittest.skipUnless(shutil.which("git"), "Git is required for local semantic sandboxes")
class GitScriptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="kstack-git-", dir=os.environ.get("TMPDIR") or None)
        self.addCleanup(self.temp.cleanup)
        self.raw_root = Path(self.temp.name)
        self.root = self.raw_root.resolve()
        self.repo = self.root / "repo"
        self.remote = self.root / "remote.git"
        self.repo.mkdir()
        self.hooks = self.root / "empty-hooks"
        self.hooks.mkdir()
        home = self.root / "home"
        home.mkdir()
        # Same isolation as the former GitCleanupSemanticsTests: no Git routing,
        # injected config, inherited identity or credentials; only file transport.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                        KSTACK_CONFIG=str(home / "missing.json"),
                        LC_ALL="C", LANG="C",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_SYSTEM=os.devnull,
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
                        GIT_ALLOW_PROTOCOL="file", GIT_AUTHOR_NAME="Sandbox",
                        GIT_AUTHOR_EMAIL="sandbox@example.invalid",
                        GIT_COMMITTER_NAME="Sandbox",
                        GIT_COMMITTER_EMAIL="sandbox@example.invalid")
        self.real_git = shutil.which("git")
        self.git("init", "--initial-branch=main")
        self.git("config", "core.hooksPath", str(self.hooks))
        (self.repo / ".gitignore").write_text("ignored/\n")
        self.git("add", ".gitignore")
        self.base = self.commit("product.md", "Tracked product documentation\n")
        self.git("init", "--bare", "--initial-branch=main", str(self.remote))
        self.git("remote", "add", "origin", self.remote.as_uri())
        self.git("push", "origin", "main")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.env["PATH"] = str(self.bin) + os.pathsep + self.env["PATH"]

    def git(self, *args, cwd=None, check=True, env=None):
        return subprocess.run(
            [self.real_git, "-c", "core.hooksPath=" + str(self.hooks), *map(str, args)],
            cwd=cwd or self.repo, env=self.env if env is None else env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=check, timeout=15)

    def commit(self, relative, content, cwd=None):
        path = (cwd or self.repo) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        self.git("add", "--", relative, cwd=cwd)
        self.git("commit", "-m", "sandbox change", cwd=cwd)
        return self.tip(cwd=cwd)

    def tip(self, ref="HEAD", cwd=None):
        return self.git("rev-parse", ref, cwd=cwd).stdout.strip()

    def check(self, code, output, cmd, outcome, contains=None):
        """Every command ends with exactly one terminal result line matching its status."""
        self.assertEqual(code, {"done": 0, "absent": 0, "retained": 3, "error": 2}[outcome], output)
        line = output.splitlines()[-1]
        self.assertTrue(line.startswith("kstack-git " + cmd + " " + outcome + " "), line)
        if contains:
            self.assertIn(contains, line)
        return line.split(" ", 3)[3]

    def cli(self, cmd, *args, outcome="done", contains=None, cwd=None, fd_limit=None):
        def limit_descriptors():
            _, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
            limit = fd_limit if hard == resource.RLIM_INFINITY else min(fd_limit, hard)
            resource.setrlimit(resource.RLIMIT_NOFILE, (limit, hard))

        result = subprocess.run([sys.executable, "-B", str(SCRIPT), cmd, *map(str, args)],
                                cwd=cwd or self.repo, env=self.env, capture_output=True,
                                text=True, timeout=90 if fd_limit else 20,
                                preexec_fn=limit_descriptors if fd_limit else None)
        self.last_stdout = result.stdout
        return self.check(result.returncode, result.stdout, cmd, outcome, contains)

    @contextlib.contextmanager
    def sandbox(self):
        previous = Path.cwd()
        with mock.patch.dict(os.environ, self.env, clear=True):
            os.chdir(self.repo)
            try:
                yield
            finally:
                os.chdir(previous)

    def in_process(self, *args, outcome="done", contains=None):
        with self.sandbox(), contextlib.redirect_stdout(io.StringIO()) as out:
            code = kg.main(list(map(str, args)))
        self.check(code, out.getvalue(), args[0], outcome, contains)

    def local_delete(self, name="worker", expect=None, outcome="done", extra=(), contains=None):
        return self.cli("delete-local-branch", "--branch", name, "--expect", expect or self.base,
                        "--base", "origin/main", *extra, outcome=outcome, contains=contains)

    def config_digest(self, name="worker"):
        return self.cli("snapshot-branch-config", "--branch", name)

    def config_entries(self):
        return tuple(self.git("config", "--local", "--no-includes", "--null", "--list")
                     .stdout.rstrip("\0").split("\0"))

    def branch_config(self, name):
        return tuple(e for e in self.config_entries()
                     if e.partition("\n")[0].rpartition(".")[0] == "branch." + name)

    def assert_absent_ref(self, name="worker"):
        self.assertEqual(self.git("show-ref", "--verify", "--quiet", "refs/heads/" + name,
                                  check=False).returncode, 1)

    def detached(self, name="verifier"):
        path = self.root / name
        self.git("worktree", "add", "--detach", str(path), self.base)
        return path

    def scratch_digest(self, path):
        return self.cli("scratch-digest", "--path", path)

    def delete_scratch(self, path, root, digest, **expected):
        return self.cli("delete-scratch", "--path", path, "--root", root, "--expect", digest, **expected)

    def test_integrated_cleanup_and_idempotent_absence(self):
        self.git("switch", "-c", "worker")
        tip = self.commit("worker.txt", "reviewed worker result\n")
        self.git("switch", "-c", "delivery")
        delivery = self.commit("delivery.txt", "later integration\n")
        self.git("switch", "main")
        self.git("merge", "--ff-only", "delivery")
        self.git("push", "origin", "main", "worker", "delivery")
        verifier = self.detached()
        config, absence = self.config_entries(), self.config_digest()
        for outcome in ("done", "absent"):
            self.cli("remove-worktree", "--path", verifier, "--expect-head", self.base, outcome=outcome)
            self.cli("delete-remote-branch", "--remote", "origin", "--branch", "worker",
                     "--expect", tip, outcome=outcome)
            self.local_delete(expect=tip, outcome=outcome, contains="config absent")
            self.assert_absent_ref()
            self.assertEqual(self.git("ls-remote", "--heads", "origin", "refs/heads/worker").stdout, "")
            self.assertFalse(verifier.exists())
            self.assertNotIn(str(verifier), self.git("worktree", "list", "--porcelain").stdout)
        self.assertEqual(self.tip("main"), delivery)
        self.assertEqual((self.config_digest(), self.config_entries()), (absence, config))

    def test_stale_remote_lease_and_git_errors_never_absence(self):
        self.git("switch", "-c", "worker")
        self.git("push", "origin", "worker")
        advanced = self.commit("new.txt", "advanced\n")
        self.git("push", "origin", "worker")
        self.cli("delete-remote-branch", "--remote", "origin", "--branch", "worker",
                 "--expect", self.base, outcome="retained", contains="tip changed")
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "refs/heads/worker").stdout.split()[0], advanced)
        self.cli("delete-remote-branch", "--remote", "missing", "--branch", "worker",
                 "--expect", advanced, outcome="error")

    def git_wrapper(self, code):
        wrapper = self.bin / "git"
        wrapper.write_text("#!" + sys.executable + "\nimport os, sys, subprocess\n"
                           + "REAL = " + repr(self.real_git) + "\n" + code
                           + "\nos.execv(REAL, [REAL, *sys.argv[1:]])\n")
        wrapper.chmod(0o755)

    def test_remote_post_delete_read_error_is_not_absence(self):
        self.git("branch", "worker")
        self.git("push", "origin", "worker")
        self.git_wrapper("if sys.argv[1] == 'push':\n"
                         "    result = subprocess.run([REAL, *sys.argv[1:]])\n"
                         "    os.rename(" + repr(str(self.remote)) + ", "
                         + repr(str(self.root / "disconnected.git")) + ")\n"
                         "    sys.exit(result.returncode)\n")
        self.cli("delete-remote-branch", "--remote", "origin", "--branch", "worker",
                 "--expect", self.base, outcome="error")
        self.assertEqual(self.tip("worker"), self.base)

    def test_atomic_local_deletion_rejects_racing_tip(self):
        self.git("branch", "worker", self.base)
        advanced = self.commit("new.txt", "concurrent commit\n")
        self.git("push", "origin", "main")
        self.git("config", "branch.worker.note", "keep on failed CAS")
        digest = self.config_digest()
        self.git_wrapper("if sys.argv[1:4] == ['update-ref', '-d', 'refs/heads/worker']:\n"
                         "    subprocess.run([REAL, 'update-ref', 'refs/heads/worker', " + repr(advanced) + "], check=True)\n")
        self.local_delete(extra=("--config-digest", digest), outcome="retained", contains="CAS rejected")
        self.assertEqual(self.tip("worker"), advanced)
        self.assertTrue(self.branch_config("worker"))

    def test_remote_race_at_push_is_leased_not_retried(self):
        self.git("branch", "worker", self.base)
        self.git("push", "origin", "worker")
        advanced = self.commit("advance", "race\n")
        self.git("push", "origin", "main")  # object must exist on remote
        self.git_wrapper("if sys.argv[1] == 'push':\n"
                         "    assert sys.argv[2] == " + repr("--force-with-lease=refs/heads/worker:" + self.base) + "\n"
                         "    subprocess.run([REAL, '--git-dir', " + repr(str(self.remote))
                         + ", 'update-ref', 'refs/heads/worker', " + repr(advanced) + "], check=True)\n")
        self.cli("delete-remote-branch", "--remote", "origin", "--branch", "worker",
                 "--expect", self.base, outcome="retained")
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "refs/heads/worker").stdout.split()[0], advanced)

    def test_dirty_and_ignored_worktree_retained(self):
        for ignored in (False, True):
            path = self.detached("ignored" if ignored else "dirty")
            file = path / ("ignored/unknown.md" if ignored else "product.md")
            file.parent.mkdir(exist_ok=True)
            file.write_text("unrecorded content\n")
            self.cli("remove-worktree", "--path", path, outcome="retained", contains="content")
            self.assertTrue(file.exists())
            self.assertIn(str(path), self.git("worktree", "list", "--porcelain").stdout)

    def test_locked_worktree_and_branch_association(self):
        path = self.root / "locked"
        self.git("worktree", "add", "-b", "worker", str(path), self.base)
        self.git("worktree", "lock", "--reason", "active", str(path))
        self.assertEqual(self.cli("remove-worktree", "--path", path, outcome="retained"), "locked worktree")
        self.local_delete(outcome="retained", contains="associated")
        self.assertEqual(self.tip("worker"), self.base)
        self.assertEqual(self.cli("remove-worktree", "--path", self.repo, outcome="retained"), "main worktree")

    def test_paused_interactive_rebase_in_other_worktree(self):
        path = self.root / "rebasing"
        self.git("worktree", "add", "-b", "worker", str(path), self.base)
        tip = self.commit("worker.txt", "reviewed change\n", cwd=path)
        # Integrate tip so the marker, not the ancestry gate, prevents deletion.
        self.git("merge", "--ff-only", "worker")
        self.git("push", "origin", "main")
        editor = shlex.join([sys.executable, "-c", "import pathlib,sys; p=pathlib.Path(sys.argv[1]); "
                             "p.write_text(p.read_text().replace('pick ', 'edit ', 1))"])
        self.git("rebase", "-i", self.base, cwd=path, env={**self.env, "GIT_SEQUENCE_EDITOR": editor})
        self.assertEqual(self.git("symbolic-ref", "--quiet", "HEAD", cwd=path, check=False).returncode, 1)
        self.assertEqual(self.git("status", "--porcelain", cwd=path).stdout, "")
        self.local_delete(expect=tip, outcome="retained", contains="operation marker")
        self.cli("remove-worktree", "--path", path, outcome="retained", contains="operation marker")
        self.assertEqual(self.tip("worker"), tip)
        self.git("rebase", "--abort", cwd=path)

    def test_main_worktree_markers_and_symlink_markers(self):
        self.git("branch", "worker")
        # Deliberately independent of the implementation: deleting ANY marker
        # from kg.MARKERS must remove a real protection and fail this test.
        for marker in ("rebase-merge", "rebase-apply", "BISECT_START", "MERGE_HEAD",
                       "CHERRY_PICK_HEAD", "REVERT_HEAD", "sequencer"):
            file = self.repo / ".git" / marker
            file.symlink_to(self.root / "nonexistent")
            self.local_delete(outcome="retained", contains="operation marker")
            self.assertEqual(self.tip("worker"), self.base)
            file.unlink()

    def test_config_exact_section_duplicates_multiline_prefix_siblings(self):
        self.git("branch", "worker")
        self.git("push", "-u", "origin", "worker")
        for value in ("first\nline", "second"):
            self.git("config", "--add", "branch.worker.note", value)
            self.git("config", "--add", "branch.worker.extra.note", value)
        self.git("config", "branch.other.remote", "unrelated")
        snapshot = self.branch_config("worker")
        unrelated = tuple(e for e in self.config_entries() if e not in snapshot)
        digest = self.config_digest()
        self.assertEqual(digest, self.config_digest())
        self.assertNotEqual(digest, self.config_digest("absent-section"))
        self.assertRegex(digest, r"^[a-f0-9]{64}$")
        self.local_delete(extra=("--config-digest", digest))
        self.assert_absent_ref()
        self.assertEqual(self.branch_config("worker"), ())
        self.assertEqual(self.config_entries(), unrelated)
        self.assertEqual(len(self.branch_config("worker.extra")), 2)

    def test_changed_missing_and_nonlocal_config_proofs_retained(self):
        for case in ("changed", "missing", "global"):
            name = "worker-" + case
            self.git("branch", name)
            self.git("config", "branch." + name + ".note", "owned")
            digest = self.config_digest(name)
            extra = ("--config-digest", digest)
            if case == "changed":
                self.git("config", "branch." + name + ".note", "another writer")
            elif case == "missing":
                extra = ()
            else:
                global_file = self.root / "global-config"
                global_file.write_text('[branch "' + name + '"]\n note = global\n')
                self.env["GIT_CONFIG_GLOBAL"] = str(global_file)
                extra = ("--config-digest", self.config_digest(name))
            self.local_delete(name=name, extra=extra, outcome="retained", contains="local-ref deleted")
            self.assert_absent_ref(name)
            self.assertTrue(self.branch_config(name))
            # With the ref gone there is no CAS proof: even a matching digest removes nothing.
            before, digest = (self.repo / ".git/config").read_bytes(), self.config_digest(name)
            self.local_delete(name=name, extra=("--config-digest", digest),
                              outcome="retained", contains="config remains")
            self.assertEqual((self.repo / ".git/config").read_bytes(), before)
            self.assertEqual(self.config_digest(name), digest)

    def test_branch_config_outside_one_local_file_is_retained(self):
        for case, message in (("included", "included config"), ("multiple", "not in one local file"),
                              ("global", "not in one local file")):
            with self.subTest(case=case):
                name = "worker-" + case
                self.git("branch", name)
                if case == "multiple":
                    self.git("config", "branch." + name + ".note", "local entry")
                external = self.root / (name + ".config")
                content = '[branch "' + name + '"]\n note = external entry\n'
                external.write_text(content)
                if case == "global":
                    self.env["GIT_CONFIG_GLOBAL"] = str(external)
                    self.assertEqual(self.branch_config(name), ())
                else:
                    self.git("config", "--add", "include.path", str(external))
                digest = self.config_digest(name)
                self.assertNotEqual(digest, self.config_digest("absent-section"))
                local_before = self.branch_config(name)
                self.local_delete(name=name, extra=("--config-digest", digest), outcome="retained",
                                  contains=message)
                self.assert_absent_ref(name)
                self.assertEqual(external.read_text(), content)
                self.assertEqual(self.branch_config(name), local_before)
                self.assertIn("external entry", self.git("config", "--includes", "--get-all",
                                                        "branch." + name + ".note").stdout.splitlines())

    def test_config_digest_covers_scope_origin_and_file(self):
        first, second = self.root / "first.config", self.root / "second.config"
        for config in (first, second):
            config.write_text('[branch "worker"]\n note = same value\n')
        self.env["GIT_CONFIG_GLOBAL"] = str(first)
        global_first = self.config_digest()
        self.env["GIT_CONFIG_GLOBAL"] = str(second)
        global_second = self.config_digest()
        self.assertNotEqual(global_first, global_second, "origin/file must enter digest")
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=str(first), GIT_CONFIG_NOSYSTEM="0")
        system_first = self.config_digest()
        self.assertNotEqual(global_first, system_first, "scope must enter digest even for the SAME file")

    def test_config_snapshot_and_deletion_from_deep_subdirectory(self):
        self.git("branch", "worker")
        self.git("config", "branch.worker.note", "owned")
        digest = self.config_digest()
        sub = self.repo / "sub/deep"
        sub.mkdir(parents=True)
        self.assertEqual(self.cli("snapshot-branch-config", "--branch", "worker", cwd=sub), digest)
        self.cli("delete-local-branch", "--branch", "worker", "--expect", self.base,
                 "--base", "origin/main", "--config-digest", digest, cwd=sub)
        self.assert_absent_ref()
        self.assertEqual(self.branch_config("worker"), ())

    def test_config_snapshot_in_bare_repo_and_its_linked_worktree(self):
        absent = self.cli("snapshot-branch-config", "--branch", "worker", cwd=self.remote)
        for value in ("first\nline", "second"):
            self.git("config", "--add", "branch.worker.note", value, cwd=self.remote)
        self.git("config", "branch.worker.extra.note", "prefix sibling", cwd=self.remote)
        before = (self.remote / "config").read_bytes()
        digest = self.cli("snapshot-branch-config", "--branch", "worker", cwd=self.remote)
        self.assertRegex(digest, r"^[a-f0-9]{64}$")
        self.assertNotEqual(digest, absent)
        self.assertEqual(self.cli("snapshot-branch-config", "--branch", "worker",
                                  cwd=self.remote / "objects"), digest)
        linked = self.root / "bare-linked"
        self.git("worktree", "add", "--detach", str(linked), self.base, cwd=self.remote)
        self.assertEqual(self.cli("snapshot-branch-config", "--branch", "worker", cwd=linked), digest)
        self.assertEqual((self.remote / "config").read_bytes(), before)

    def test_deletion_readbacks_catch_git_reporting_false_success(self):
        for name, ignored, message, kept in (
                ("ref", "sys.argv[1:3] == ['update-ref', '-d']", "ref remains", True),
                ("config", "'--remove-section' in sys.argv", "section remains", False)):
            with self.subTest(name=name):
                self.git("branch", name)
                self.git("config", "branch." + name + ".note", "retain until absence proven")
                digest, before = self.config_digest(name), self.branch_config(name)
                self.git_wrapper("if " + ignored + ":\n    sys.exit(0)\n")
                self.local_delete(name=name, extra=("--config-digest", digest), outcome="retained",
                                  contains=message)
                if kept:
                    self.assertEqual(self.tip(name), self.base)
                else:
                    self.assert_absent_ref(name)
                self.assertEqual(self.branch_config(name), before)

    def prepare_sync(self, conflict=False):
        self.git("switch", "-c", "owned-local")
        original = self.commit("product.md" if conflict else "local.txt", "owned local edit\n")
        self.git("switch", "-c", "delivered", self.base)
        delivered = self.commit("product.md" if conflict else "delivered.txt", "remote work\n")
        self.git("push", "origin", "HEAD:main")
        return original, delivered

    def test_sync_ignored_files_survive_ff_and_owned_rebase(self):
        original, delivered = self.prepare_sync()
        self.git("switch", "main")
        ignored = self.repo / "ignored/dependency"
        ignored.parent.mkdir()
        ignored.write_text("keep local dependency\n")
        self.cli("sync-local", "--base", "main")
        self.assertEqual(self.tip(), delivered)
        self.assertEqual(ignored.read_text(), "keep local dependency\n")
        # Restore the old base to exercise the not-checked-out CAS path as well.
        self.git("switch", "owned-local")
        self.git("update-ref", "refs/heads/main", self.base, delivered)
        self.cli("sync-local", "--base", "main", "--owned-branch", "owned-local",
                 "--owned-expect", original)
        self.assertEqual(self.tip("main"), delivered)
        self.assertNotEqual(self.tip(), original)
        self.git("merge-base", "--is-ancestor", delivered, "HEAD")
        self.assertEqual((self.repo / "local.txt").read_text(), "owned local edit\n")
        self.assertEqual(ignored.read_text(), "keep local dependency\n")
        self.assertIn('"status": ""', self.last_stdout)
        self.assertEqual(self.git("status", "--porcelain").stdout, "")

    def test_sync_refuses_ignored_path_overwrite_by_ff_and_rebase(self):
        original, _ = self.prepare_sync()
        path = self.repo / "ignored/new.txt"
        path.parent.mkdir()
        path.write_text("newly tracked upstream\n")
        self.git("add", "--force", "ignored/new.txt")
        self.git("commit", "-m", "track formerly ignored path")
        delivered = self.tip()
        self.git("push", "origin", "HEAD:main")
        self.git("switch", "main")
        path.parent.mkdir(exist_ok=True)
        path.write_text("unique ignored local data\n")
        for current, head, options in (
                ("main", self.base, ()),
                ("owned-local", original, ("--owned-branch", "owned-local", "--owned-expect", original))):
            with self.subTest(current=current):
                self.git("switch", current)
                self.cli("sync-local", "--base", "main", *options, outcome="retained", contains="overwritten")
                self.assertEqual(self.tip(), head)
                self.assertEqual(self.tip("main"), self.base)
                self.assertEqual(self.tip("origin/main"), delivered)
                self.assertEqual(path.read_text(), "unique ignored local data\n")
                for marker in ("MERGE_HEAD", "rebase-merge", "rebase-apply"):
                    self.assertFalse((self.repo / ".git" / marker).exists())

    def test_sync_conflict_preserves_commits(self):
        original, delivered = self.prepare_sync(conflict=True)
        self.git("switch", "owned-local")
        self.cli("sync-local", "--base", "main", "--owned-branch", "owned-local",
                 "--owned-expect", original, outcome="retained", contains="commits preserved")
        self.assertEqual(self.tip(), original)
        self.assertEqual(self.tip("main"), delivered)
        self.assertEqual((self.repo / "product.md").read_text(), "owned local edit\n")
        self.assertEqual(self.git("status", "--porcelain").stdout, "")
        self.assertFalse((self.repo / ".git/rebase-merge").exists())

    def test_sync_dirty_divergent_unowned_and_stale_owned_retained(self):
        original, delivered = self.prepare_sync()
        self.cli("sync-local", "--base", "main", outcome="retained", contains="unowned")
        self.git("switch", "owned-local")
        self.cli("sync-local", "--base", "main", "--owned-branch", "owned-local",
                 "--owned-expect", self.base, outcome="retained", contains="tip changed")
        (self.repo / "dirty").write_text("unknown")
        self.cli("sync-local", "--base", "main", "--owned-branch", "owned-local",
                 "--owned-expect", original, outcome="retained", contains="dirty")
        (self.repo / "dirty").unlink()
        self.git("switch", "main")
        divergence = self.commit("divergence", "do not discard")
        self.cli("sync-local", "--base", "main", outcome="retained", contains="divergent")
        self.assertEqual(self.tip(), divergence)
        self.assertEqual(self.tip("owned-local"), original)
        self.assertEqual(self.tip("origin/main"), delivered)

    def test_detached_checkout_cannot_be_owned_by_empty_branch(self):
        original, delivered = self.prepare_sync()
        self.git("switch", "--detach", original)
        for owned in ("", "owned-local"):
            self.cli("sync-local", "--base", "main", "--owned-branch", owned, "--owned-expect", original,
                     outcome="retained", contains="unowned or detached")
            self.assertEqual(self.tip(), original)
            self.assertEqual(self.tip("main"), self.base)
            self.assertEqual(self.tip("origin/main"), delivered)

    def test_sync_base_associated_elsewhere_and_operation_markers(self):
        self.git("worktree", "add", "-b", "owned-local", str(self.root / "other"), self.base)
        self.git("switch", "--detach")
        self.git("worktree", "add", str(self.root / "base-checkout"), "main")
        self.git("worktree", "remove", str(self.root / "other"))
        self.git("switch", "owned-local")
        self.cli("sync-local", "--base", "main", "--owned-branch", "owned-local",
                 "--owned-expect", self.base, outcome="retained", contains="base checked out")
        marker = self.repo / ".git/REVERT_HEAD"
        marker.write_text(self.base)
        self.cli("sync-local", "--base", "main", "--owned-branch", "owned-local",
                 "--owned-expect", self.base, outcome="retained", contains="operation marker")
        self.assertEqual(self.tip(), self.base)
        self.assertIn('"upstream":', self.last_stdout)
        self.assertIn('"status":', self.last_stdout)

    def test_symbolic_local_branch_cannot_delete_its_target(self):
        self.git("symbolic-ref", "refs/heads/worker", "refs/heads/main")
        self.local_delete(outcome="retained", contains="symbolic ref")
        self.assertEqual(self.tip("main"), self.base)
        self.assertEqual(self.tip("worker"), self.base)

    def test_unique_unmerged_commit_retained(self):
        self.git("switch", "-c", "worker")
        tip = self.commit("unique.txt", "not delivered\n")
        self.git("switch", "main")
        self.local_delete(expect=tip, outcome="retained", contains="unmerged")
        self.assertEqual(self.tip("worker"), tip)

    def test_scratch_untracked_literal_vs_tracked(self):
        for name in ("owned[1]*.md", ":(top)product.md"):
            artifact = self.repo / name
            artifact.write_text("ephemeral, not the tracked product.md")
            self.delete_scratch(artifact, self.repo, self.scratch_digest(artifact))
            self.assertFalse(artifact.exists())
        product = self.repo / "product.md"
        self.delete_scratch(product, self.repo, self.scratch_digest(product),
                            outcome="retained", contains="tracked")
        self.assertTrue(product.exists())

    def test_empty_tracked_gitlink_directory_is_not_scratch(self):
        sub = self.repo / "submodule"
        sub.mkdir()
        self.git("update-index", "--add", "--cacheinfo", "160000," + self.base + ",submodule")
        self.git("commit", "-m", "fixture gitlink")
        before = self.git("status", "--porcelain").stdout
        self.delete_scratch(sub, self.repo, self.scratch_digest(sub), outcome="retained", contains="tracked")
        self.assertTrue(sub.is_dir())
        self.assertEqual(self.git("status", "--porcelain").stdout, before)

    def test_corrupt_index_cannot_authorize_tracked_scratch_deletion(self):
        product = self.repo / "product.md"
        before = product.read_bytes()
        digest = self.scratch_digest(product)
        (self.repo / ".git/index").write_bytes(b"corrupt index")
        self.delete_scratch(product, self.repo, digest,
                 outcome="error", contains="cannot prove untracked")
        self.assertEqual(product.read_bytes(), before)
        with self.sandbox(), self.assertRaisesRegex(kg.Failure, "git:"):
            kg.clean()

    def test_corrupt_head_is_not_outside_a_repository(self):
        product = self.repo / "product.md"
        before = product.read_bytes()
        digest = self.scratch_digest(product)
        (self.repo / ".git/HEAD").write_text("garbage HEAD\n")
        self.delete_scratch(product, self.repo, digest,
                 outcome="error", contains="cannot inspect scratch repository")
        self.assertEqual(product.read_bytes(), before)
        with self.sandbox(), self.assertRaisesRegex(kg.Failure, "git:"):
            kg.worktrees()
        with self.sandbox(), self.assertRaisesRegex(kg.Failure, "git:"):
            kg.ref_tip("refs/heads/main")

    def test_corrupt_ref_warning_is_not_absence(self):
        self.git("branch", "worker")
        (self.repo / ".git/refs/heads/worker").write_text("not an object id\n")
        self.local_delete(outcome="error", contains="uninspectable refs")
        self.assertTrue((self.repo / ".git/refs/heads/worker").exists())

    def test_scratch_directory_with_tracked_member_is_retained(self):
        directory = self.repo / "owned"
        directory.mkdir()
        (directory / "ephemeral").write_text("temporary")
        self.commit("owned/product", "tracked product")
        self.delete_scratch(directory, self.repo, self.scratch_digest(directory),
                            outcome="retained", contains="tracked")
        self.assertTrue((directory / "ephemeral").exists())

    def test_scratch_symlinks_escape_hash_and_entry_changes(self):
        owned = self.root / "owned"
        owned.mkdir()
        scratch = owned / "scratch"
        scratch.mkdir()
        file = scratch / "fixture"
        file.write_text("original")
        digest = self.scratch_digest(scratch)
        file.write_text("changed")
        self.delete_scratch(scratch, owned, digest,
                 outcome="retained", contains="changed")
        file.write_text("original")
        (scratch / "extra").write_text("extra")
        self.delete_scratch(scratch, owned, digest,
                 outcome="retained", contains="changed")
        (scratch / "extra").unlink()
        link = owned / "link"
        link.symlink_to(scratch, target_is_directory=True)
        for path, expected in ((link, digest), (link / "fixture", self.scratch_digest(file))):
            self.delete_scratch(path, owned, expected,
                     outcome="retained", contains="symlink")
        for path in (scratch / "../link/fixture", link / "../scratch"):
            self.delete_scratch(path, owned, digest,
                     outcome="retained", contains="ancestor escape")
        self.cli("scratch-digest", "--path", link, outcome="retained", contains="symlink")
        # Digest has no owned-root argument: canonical ancestor aliases are OK,
        # but deletion above never follows a symlink beneath its owned root.
        self.assertEqual(self.scratch_digest(link / "fixture"), self.scratch_digest(file))
        (scratch / "sym").symlink_to(file)
        self.cli("scratch-digest", "--path", scratch, outcome="retained", contains="symlink")
        (scratch / "sym").unlink()
        for path in (owned, self.repo / "product.md", owned / "../repo/product.md"):
            self.delete_scratch(path, owned, digest,
                     outcome="retained")
        self.delete_scratch(scratch, owned, digest)
        self.delete_scratch(scratch, owned, digest, outcome="absent")
        self.assertFalse(scratch.exists())
        self.assertTrue((self.repo / "product.md").exists())

    def test_symlink_owned_root_leaf_is_not_followed(self):
        victim = self.root / "victim"
        file = victim / "dir/fixture"
        file.parent.mkdir(parents=True)
        file.write_text("unrelated user data")
        link = self.root / "rootlink"
        link.symlink_to(victim, target_is_directory=True)
        digest = self.scratch_digest(file)
        for root in (str(link), str(link) + "/"):
            self.delete_scratch(link / "dir/fixture", root, digest, outcome="retained", contains="symlink owned root")
            self.assertEqual(file.read_text(), "unrelated user data")
        link.unlink()
        link.symlink_to(self.root / "missing", target_is_directory=True)
        self.delete_scratch(link / "dir/fixture", link, digest, outcome="retained", contains="symlink owned root")

    def test_directory_nofollow_blocks_escape_with_the_file_own_digest(self):
        owned = self.root / "owned"
        owned.mkdir()
        victim = self.root / "victim"
        victim.mkdir()
        file = victim / "fixture"
        file.write_text("unrelated user data")
        (owned / "link").symlink_to(victim, target_is_directory=True)
        self.delete_scratch(owned / "link/fixture", owned, self.scratch_digest(file), outcome="retained",
                 contains="symlink or changed directory component")
        self.assertEqual(file.read_text(), "unrelated user data")

    def test_git_routing_and_error_message_guards_outside_any_repo(self):
        owned = self.root / "owned"
        owned.mkdir()
        file = owned / "fixture"
        file.write_text("owned, but Git errors do not authorize deletion")
        digest = self.scratch_digest(file)
        for key, value in (("GIT_DIR", str(self.root / "missing.git")),
                           ("GIT_DIR", ""),
                           ("GIT_WORK_TREE", str(self.root / "missing-worktree"))):
            with self.subTest(key=key, value=value):
                self.env.pop("GIT_DIR", None)
                self.env.pop("GIT_WORK_TREE", None)
                self.env[key] = value
                self.delete_scratch(file, owned, digest,
                         outcome="error", contains="cannot inspect scratch repository")
                self.assertTrue(file.is_file())

    def test_scratch_recheck_after_git_inspection(self):
        # An added entry is visible only to the second snapshot: nothing may be deleted first.
        for changed in ("kept", "added"):
            with self.subTest(changed=changed):
                scratch = self.repo / ("owned-" + changed)
                scratch.mkdir()
                (scratch / "kept").write_text("before")
                digest = self.scratch_digest(scratch)
                self.git_wrapper("if 'ls-files' in sys.argv:\n"
                                 "    open(" + repr(str(scratch / changed)) + ", 'w').write('raced')\n")
                self.delete_scratch(scratch, self.repo, digest, outcome="retained",
                                    contains="changed before unlink")
                self.assertEqual((scratch / changed).read_text(), "raced")
                self.assertTrue((scratch / "kept").exists())

    def test_scratch_ancestor_swap_cannot_escape(self):
        # Swapped after the last snapshot: the moved file survives. Swapped during
        # unlink: only the pinned original is removed. The victim survives both.
        for moment, original_kept in (("snapshot", True), ("unlink", False)):
            with self.subTest(moment=moment):
                owned = self.root / (moment + "-owned")
                scratch = owned / "scratch"
                scratch.mkdir(parents=True)
                (scratch / "fixture").write_text("owned")
                victim = self.root / (moment + "-victim")
                victim.mkdir()
                (victim / "fixture").write_text("unrelated user data")
                digest = self.scratch_digest(scratch)
                target, name = (kg, "scratch_snapshot") if moment == "snapshot" else (kg.os, "unlink")
                real, calls, trigger = getattr(target, name), [], 2 if moment == "snapshot" else 1

                def swap():
                    scratch.rename(owned / "moved")
                    scratch.symlink_to(victim, target_is_directory=True)

                def swapped(*args, **kwargs):
                    calls.append(1)
                    if moment == "unlink" and len(calls) == trigger:
                        swap()
                    result = real(*args, **kwargs)
                    if moment == "snapshot" and len(calls) == trigger:
                        swap()
                    return result

                with mock.patch.object(target, name, side_effect=swapped):
                    self.in_process("delete-scratch", "--path", scratch, "--root", owned, "--expect", digest,
                                    outcome="retained", contains="changed before unlink")
                self.assertEqual((victim / "fixture").read_text(), "unrelated user data")
                self.assertEqual((owned / "moved/fixture").exists(), original_kept)

    @unittest.skipUnless(resource is not None, "requires POSIX descriptor limits")
    def test_wide_and_nested_scratch_under_256_fd_limit_is_complete_and_idempotent(self):
        owned = self.root / "owned"
        scratch = owned / "nested/scratch"
        for relative in (*("d%03d/fixture" % i for i in range(270)), "a/a/file", "a/b/file",
                         "b/a/file", "scratch/fixture"):
            path = scratch / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(relative)
        digest = self.scratch_digest(scratch)
        for outcome in ("done", "absent"):
            self.delete_scratch(scratch, owned, digest, fd_limit=256, outcome=outcome)
            self.assertFalse(scratch.exists())
            self.assertEqual(list((owned / "nested").iterdir()), [])

    def path_aliases(self):
        alias = self.root / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        paths = [alias, self.raw_root]
        if (sys.platform == "darwin" and Path("/var").is_symlink()
                and Path("/private/var") in self.root.parents):
            paths.append(Path("/var") / self.root.relative_to("/private/var"))
        return paths

    def test_canonical_worktree_aliases_include_macos_var_tmpdir(self):
        aliases = self.path_aliases()
        for index, alias in enumerate(aliases):
            name = "missing-" + str(index)
            path = self.root / name
            self.git("worktree", "add", "--detach", str(alias / name), self.base)
            shutil.rmtree(path)
            self.cli("remove-worktree", "--path", alias / name, outcome="retained", contains="metadata")
            self.assertIn(str(path), self.git("worktree", "list", "--porcelain").stdout)
            self.assertFalse(path.exists())
        existing = self.detached("existing")
        self.cli("remove-worktree", "--path", aliases[0] / existing.name)
        self.assertFalse(existing.exists())
        self.cli("remove-worktree", "--path", aliases[0] / "repo", outcome="retained", contains="main worktree")

    def test_canonical_scratch_aliases_include_macos_var_tmpdir(self):
        for index, alias in enumerate(self.path_aliases()):
            name = "owned-" + str(index)
            owned = self.root / name
            owned.mkdir()
            scratch = owned / "scratch"
            scratch.write_text("ephemeral")
            digest = self.scratch_digest(scratch)
            self.assertEqual(self.scratch_digest(alias / name / "scratch"), digest)
            self.delete_scratch(alias / name / "scratch", alias / name, digest)
            self.assertFalse(scratch.exists())

    def test_inaccessible_parent_is_error_not_absence(self):
        parent = self.root / "inaccessible"
        parent.mkdir()
        path = parent / "existing"
        path.mkdir()
        parent.chmod(0)
        try:
            try:
                path.lstat()
            except PermissionError:
                pass
            else:
                self.skipTest("test requires an unprivileged uid enforcing EACCES")
            self.cli("remove-worktree", "--path", path, outcome="error")
            self.cli("delete-scratch", "--path", path, "--root", self.root,
                     "--expect", "not-an-absence-proof", outcome="error")
        finally:
            parent.chmod(0o700)
        self.assertTrue(path.is_dir())

    def test_worktree_symlink_leaf_cannot_remove_another_worktree(self):
        first, second = self.detached("wtA"), self.detached("wtB")
        outside = self.root / "outside/child"
        outside.mkdir(parents=True)
        ancestor = self.root / "ancestor"
        ancestor.symlink_to(outside, target_is_directory=True)
        # Resolve the parent before '..', rather than lexically collapsing it
        # onto the unrelated registered wtB in self.root.
        self.cli("remove-worktree", "--path", ancestor / "../wtB", outcome="absent")
        self.assertTrue(second.is_dir())
        alias = self.root / "link"
        alias.symlink_to(second, target_is_directory=True)
        self.cli("remove-worktree", "--path", alias, outcome="retained", contains="not a registered")
        self.assertTrue(second.is_dir())
        self.assertTrue(alias.is_symlink())
        shutil.rmtree(first)
        first.symlink_to(second, target_is_directory=True)
        self.cli("remove-worktree", "--path", first, outcome="retained", contains="uninspectable")
        self.assertTrue(first.is_symlink())
        self.assertTrue((second / "product.md").is_file())
        entries = self.git("worktree", "list", "--porcelain").stdout
        self.assertIn("worktree " + str(first) + "\n", entries)
        self.assertIn("worktree " + str(second) + "\n", entries)

    def test_empty_path_and_root_are_errors_before_any_mutation(self):
        worktree = self.detached()
        self.cli("remove-worktree", "--path", "", "--expect-head", self.base,
                 cwd=worktree, outcome="error", contains="empty")
        self.assertTrue((worktree / "product.md").is_file())
        self.assertIn(str(worktree), self.git("worktree", "list", "--porcelain").stdout)
        owned = self.root / "owned"
        scratch = owned / "scratch"
        scratch.mkdir(parents=True)
        file = scratch / "fixture"
        file.write_text("owned fixture")
        directory_digest, file_digest = self.scratch_digest(scratch), self.scratch_digest(file)
        self.cli("scratch-digest", "--path", "", cwd=scratch, outcome="error", contains="empty")
        self.delete_scratch("", owned, directory_digest,
                 cwd=scratch, outcome="error", contains="empty")
        self.delete_scratch(file, "", file_digest,
                 cwd=owned, outcome="error", contains="empty")
        self.assertTrue(file.is_file())
        self.assertEqual(self.scratch_digest(scratch), directory_digest)

    def test_unregistered_or_changed_head_worktree_retained(self):
        path = self.detached()
        tip = self.commit("extra", "unique worktree commit", cwd=path)
        self.cli("remove-worktree", "--path", path, "--expect-head", self.base,
                 outcome="retained", contains="HEAD changed")
        self.cli("remove-worktree", "--path", path, "--expect-head", "", outcome="error", contains="invalid SHA")
        self.cli("remove-worktree", "--path", self.root, outcome="retained", contains="not a registered")
        self.assertEqual(self.tip(cwd=path), tip)

    def fake_gh(self, head=None, merge=None, polls=1, initial="OPEN",
                poll_head=None, poll_base=None, poll_state=None, base_sha=None,
                base_name="main", repo="o/r", withdraw=False):
        self.gh_state = self.root / "gh-state.json"
        self.gh_state.write_text(json.dumps(dict(head=head or self.base, merge=merge or self.base,
                                                 polls=polls, state=initial, calls=[], requested=False,
                                                 base=base_name, base_sha=base_sha or self.base, repo=repo, withdraw=withdraw,
                                                 poll_head=poll_head,
                                                 poll_base=poll_base, poll_state=poll_state)))
        self.env["FAKE_GH_STATE"] = str(self.gh_state)
        executable = self.bin / "gh"
        executable.write_text("#!" + sys.executable + "\n" + '''import json, os, pathlib, sys
p = pathlib.Path(os.environ['FAKE_GH_STATE'])
s = json.loads(p.read_text())
s['calls'].append(sys.argv[1:])
def save():
    temp = p.with_name(p.name + str(os.getpid()))
    temp.write_text(json.dumps(s))
    temp.replace(p)
save()  # attempted calls stay recorded even when validation below fails
if sys.argv[1:3] == ['pr', 'merge']:
    assert '--delete-branch' not in sys.argv
    assert sys.argv[-2:] == ['--match-head-commit', s['head']]
    s['requested'] = True
    # A concurrent log writer must be excluded while the merge is submitted.
    import fcntl
    path = pathlib.Path(os.environ['HOME'], '.local/state/kstack/job.jsonl')
    if path.exists():
        with path.open() as log:
            try:
                fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
                s['locked'] = False
            except BlockingIOError:
                s['locked'] = True
elif sys.argv[1:3] == ['api', 'graphql']:
    query = next(a for a in sys.argv if a.startswith('query='))
    for field in ('nameWithOwner', 'pullRequest(number:$pr)', 'number', 'state', 'headRefOid',
                  'baseRefName', 'baseRef', 'target', 'oid'):
        assert field in query, field
    if s['withdraw']:
        pathlib.Path(os.environ['KSTACK_CONFIG']).write_text('{"finish":{"allow_merge":false}}')
    print(json.dumps({'data': {'repository': {'nameWithOwner': s['repo'], 'pullRequest': {
        'number': int(sys.argv[-1].split('=')[1]), 'state': s['state'], 'headRefOid': s['head'], 'baseRefName': s['base'],
        'baseRef': {'target': {'oid': s['base_sha']}}}}}}))
else:
    if s['requested']:
        s['polls'] -= 1
        if s['polls'] <= 0:
            s['state'] = 'MERGED'
        for field in ('head', 'base', 'state'):
            if s['poll_' + field] is not None:
                s[field] = s['poll_' + field]
    print(json.dumps(dict(state=s['state'], headRefOid=s['head'],
                         mergeCommit={'oid': s['merge']}, baseRefName=s['base'])))
save()
''')
        executable.chmod(0o755)

    def log(self, *args):
        with mock.patch.dict(os.environ, self.env, clear=True), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = kl.main([str(a) for a in args])
        self.assertEqual(code, 0, err.getvalue())

    def agent(self, name, parent="lead", job="job", role="workers"):
        self.log("agent", job, "--id", name, "--parent", parent, "--role", role, "--task", "t")

    def start_job(self, job="job", repo="o/r", owner=True, approve=(7,)):
        self.log("start", job, "--lead", "lead", *(("--repo", repo) if repo else ()))
        self.agent("owner", job=job)
        self.agent("tester", job=job, role="verifiers")
        if owner:
            self.log("owner", job, "--pr", "7", "--agent", "owner")
        if approve:
            self.log("approve", job, "--by", "lead", *[x for n in approve for x in ("--pr", n)])

    def verdict(self, head=None, base_sha=None, result="PASS", testers=("tester",), job="job",
                pr=7, base_ref="main"):
        self.log("test", job, *(("--pr", pr) if pr else ()), "--head", head or self.base,
                 "--base-ref", base_ref, "--base-sha", base_sha or self.base,
                 *[x for t in testers for x in ("--tester", t)],
                 "--result", result, "--evidence", "fixture checks")

    def merge_args(self, head=None, method="merge", job="job", actor="owner", repo="o/r", pr=7):
        return ["merge-pr", "--job", job, "--actor", actor, "--repo", repo, "--pr", str(pr),
                "--match-head", head or self.base, "--method", method, "--timeout-seconds", "2"]

    def merge_cli(self, *extra, outcome="done", contains=None, head=None, method="merge"):
        args = self.merge_args(head, method)
        return self.cli(*args, *extra, outcome=outcome, contains=contains)

    def submitted(self):
        """Every attempted `gh pr merge`, including ones the fixture itself rejected."""
        return [c for c in json.loads(self.gh_state.read_text())["calls"] if c[:2] == ["pr", "merge"]]

    def api_calls(self):
        return json.loads(self.gh_state.read_text())["calls"]

    def refused(self, contains=None, args=None, **kwargs):
        """Refusal means zero submitted merges, checked before anything else."""
        args = self.merge_args(**kwargs) if args is None else args
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], cwd=self.repo,
                                env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(self.submitted(), [], "merge was submitted")
        self.check(result.returncode, result.stdout, "merge-pr", "error", contains)

    def allow_merge(self):
        Path(self.env["KSTACK_CONFIG"]).write_text('{"finish":{"allow_merge":true}}')

    def test_merge_requires_identity_ownership_and_permission(self):
        self.fake_gh()
        self.allow_merge()
        self.refused(args=["merge-pr", "--pr", "7", "--match-head", self.base,
                           "--method", "merge", "--timeout-seconds", "2"])
        Path(self.env["KSTACK_CONFIG"]).unlink()
        self.start_job("unowned", owner=False)
        self.refused("owner", job="unowned")
        self.start_job(approve=(8,))  # approval for another PR only
        self.verdict()
        self.refused(args=self.merge_args() + ["--user-consented"])
        # Repository-controlled settings never grant permission, nor does a numeric truth.
        (self.repo / "config.json").write_text('{"finish":{"allow_merge":true}}')
        (self.repo / ".kstack").mkdir()
        (self.repo / ".kstack/project.json").write_text('{"finish":{"allow_merge":true}}')
        self.git("config", "finish.allow-merge", "true")
        self.refused("permission")
        Path(self.env["KSTACK_CONFIG"]).write_text('{"finish":{"allow_merge":1}}')
        self.refused("permission")
        self.allow_merge()
        for actor in ("lead", "tester", "ghost"):
            with self.subTest(actor=actor):
                self.refused("owner", actor=actor)
        self.assertEqual(self.api_calls(), [])
        self.merge_cli(contains=self.base)

    def test_merge_rejects_cross_repo_same_pr(self):
        self.fake_gh()
        self.start_job()
        self.verdict()
        self.allow_merge()
        self.refused("repository", repo="other/r")
        self.start_job("local", repo=None)
        self.verdict(job="local")
        self.refused("repository", job="local")
        self.fake_gh(repo="other/r")
        self.refused("repository")

    def test_merge_needs_the_latest_pass_for_this_pr(self):
        self.fake_gh()
        self.allow_merge()
        self.start_job()
        self.refused("PASS")  # no verdict, despite standing permission
        self.agent("owner2")
        self.log("owner", "job", "--pr", "8", "--agent", "owner2")
        self.verdict(pr=8)
        self.refused("PASS")
        self.verdict(pr=None)  # a local-only PASS authorizes no PR
        self.refused("PASS")
        for pr in (7, None):
            for result in ("FAIL", "BLOCKED"):
                with self.subTest(pr=pr, result=result):
                    self.verdict()
                    self.verdict(pr=pr, result=result)
                    self.refused("PASS")
        self.verdict()
        self.verdict(pr=None, result="FAIL", head="c" * 40)  # another head
        self.merge_cli(contains=self.base)

    def test_merge_rejects_a_stale_or_closed_snapshot(self):
        other = self.commit("moved", "moved tip")
        self.start_job()
        self.verdict()
        for api, message, head in (
                (dict(head=other), "matched head", None),
                (dict(head=other), "PASS", other),  # proof is for the earlier head
                (dict(base_sha=other), "PASS", None),  # head unchanged, base tip advanced
                (dict(base_name="release"), "PASS", None),
                (dict(initial="MERGED"), "not OPEN", None),
                (dict(initial="CLOSED"), "not OPEN", None)):
            with self.subTest(api=api, head=head):
                self.fake_gh(**api)
                self.refused(message, head=head)
                self.assertEqual(len(self.api_calls()), 1)

    def test_merge_rejects_owner_author_and_owner_descendant_testers(self):
        self.fake_gh()
        self.start_job()
        for name, parent in (("child", "owner"), ("grandchild", "child"), ("writer", "lead"),
                             ("writerchild", "writer"), ("late", "lead")):
            self.agent(name, parent, role="reviewer")
        self.log("author", "job", "--pr", "7", "--agent", "writer")
        for testers in (("child",), ("grandchild",), ("writer",), ("writerchild",),
                        ("tester", "grandchild")):
            with self.subTest(testers=testers):
                self.verdict(testers=testers)
                self.refused("independent")
        self.verdict(testers=("late",))
        self.log("author", "job", "--pr", "7", "--agent", "late")
        self.refused("independent")

    def test_merge_accepts_independent_pass_and_pins_request(self):
        self.fake_gh(polls=3)
        self.start_job()
        self.agent("second", "tester", role="reviewer")
        self.verdict(result="FAIL")
        self.verdict(testers=("tester", "second"))
        self.merge_cli(contains=self.base)
        state = json.loads(self.gh_state.read_text())
        self.assertEqual(state["state"], "MERGED")
        self.assertEqual(state["calls"][0][:2], ["api", "graphql"])
        self.assertIn("owner=o", state["calls"][0])
        self.assertEqual(self.submitted(), [
            ["pr", "merge", "7", "--repo", "o/r", "--merge", "--match-head-commit", self.base]])
        self.assertGreaterEqual(len(state["calls"]), 5)
        for call in state["calls"][2:]:
            self.assertEqual(call[call.index("--repo") + 1], "o/r")
        self.assertIs(state["locked"], True)
        self.assertEqual(self.tip("origin/main"), self.base)

    def two_owned_prs(self):
        self.start_job(approve=(7, 8))
        self.agent("owner2")
        self.log("owner", "job", "--pr", "8", "--agent", "owner2")
        self.verdict()
        self.verdict(pr=8)

    def test_merge_two_pr_queue_needs_fresh_proof_after_base_advance(self):
        self.fake_gh()
        self.two_owned_prs()
        self.refused("owner", pr=8)  # owner of PR 7 only
        self.merge_cli()
        advanced = self.commit("advanced", "queue predecessor landed")
        self.fake_gh(base_sha=advanced)
        self.refused("PASS", pr=8, actor="owner2")

    def log_dir(self):
        return Path(self.env["HOME"]) / ".local/state/kstack"

    def test_merge_rejects_pass_from_a_second_job(self):
        self.fake_gh()
        self.start_job()
        self.verdict()
        # A forged or pre-existing second owner of the same repo PR.
        other = self.log_dir() / "other.jsonl"
        other.write_text((self.log_dir() / "job.jsonl").read_text().replace('"repo":"o/r"', '"repo":"O/R"'))
        for job in ("job", "other"):
            with self.subTest(job=job):
                self.refused("another job", job=job)
        other.write_text("junk\n")
        self.refused(str(other))
        other.unlink()
        self.merge_cli(contains=self.base)

    def test_merge_rejects_permission_withdrawn_during_snapshot(self):
        self.start_job(approve=())
        self.verdict()
        self.allow_merge()
        self.fake_gh(withdraw=True)
        self.refused("permission")

    def test_merge_lock_wait_respects_deadline(self):
        self.fake_gh()
        self.start_job()
        self.verdict()
        for held in (self.log_dir() / "job.jsonl", self.log_dir()):
            with self.subTest(held=held.name):
                fd = os.open(held, os.O_RDONLY)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                    self.refused("timeout", args=self.merge_args() + ["--timeout-seconds", "0.5"])
                finally:
                    os.close(fd)
        self.assertEqual(self.api_calls(), [])

    def test_merge_serializes_pending_merges_and_keeps_logging_open(self):
        self.fake_gh(polls=1000)
        self.two_owned_prs()
        first = subprocess.Popen(
            [sys.executable, "-B", str(SCRIPT), *self.merge_args(), "--timeout-seconds", "8"],
            cwd=self.repo, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 10
            while not json.loads(self.gh_state.read_text())["requested"]:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.05)
            subprocess.run([sys.executable, "-B", str(LOG), "decision", "job", "--by", "lead",
                            "--text", "logging continues while pending"],
                           env=self.env, check=True, capture_output=True, timeout=5)
            second = self.merge_args(actor="owner2", pr=8) + ["--timeout-seconds", "1"]
            result = subprocess.run([sys.executable, "-B", str(SCRIPT), *second], cwd=self.repo,
                                    env=self.env, capture_output=True, text=True, timeout=20)
            self.assertEqual([c[2] for c in self.submitted()], ["7"])
            self.assertIn("timeout", result.stdout)
            self.assertIsNone(first.poll(), "first merge should still be pending")
        finally:
            first.kill()
            first.communicate()

    def test_sibling_listing_failure_refuses_ownership_and_merge(self):
        self.fake_gh()
        self.start_job()
        self.verdict()
        owned = (self.log_dir() / "job.jsonl").read_bytes()

        def failing(real):
            def call(path=".", *args, **kwargs):
                if not isinstance(path, int) and Path(path) == self.log_dir():
                    raise PermissionError("injected listing failure")
                return real(path, *args, **kwargs)
            return call

        broken = mock.patch.multiple(os, scandir=failing(os.scandir), listdir=failing(os.listdir))
        with self.subTest("owner"), broken, self.sandbox(), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = kl.main(["owner", "job", "--pr", "8", "--agent", "owner"])
            self.assertEqual((code, (self.log_dir() / "job.jsonl").read_bytes()), (2, owned))
            self.assertIn("injected listing failure", err.getvalue())
        (self.log_dir() / "job.jsonl").write_bytes(owned)
        with self.subTest("merge"), broken:
            with self.sandbox(), contextlib.redirect_stdout(io.StringIO()) as out:
                code = kg.main(self.merge_args())
            self.assertEqual(self.submitted(), [], "merge was submitted")
            self.check(code, out.getvalue(), "merge-pr", "error", "injected listing failure")

    def test_merge_stalled_stdout_does_not_hold_the_directory_lock(self):
        self.fake_gh()
        self.start_job()
        self.verdict()
        reader, writer = os.pipe()
        os.set_blocking(writer, False)
        filled = 0
        with contextlib.suppress(BlockingIOError):
            while True:
                filled += os.write(writer, b"x" * 4096)
        os.set_blocking(writer, True)
        process = subprocess.Popen(
            [sys.executable, "-B", str(SCRIPT), *self.merge_args()], cwd=self.repo,
            env=dict(self.env, PYTHONUNBUFFERED="1"), stdout=writer, stderr=subprocess.DEVNULL)
        os.close(writer)
        lock = os.open(self.log_dir(), os.O_RDONLY)
        stream = os.fdopen(reader, "rb")
        try:
            deadline = time.monotonic() + 10
            while json.loads(self.gh_state.read_text())["state"] != "MERGED":
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.05)
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    self.assertLess(time.monotonic(), deadline, "directory lock held while printing")
                    time.sleep(0.05)
            fcntl.flock(lock, fcntl.LOCK_UN)
            self.assertIsNone(process.poll(), "merge should be stalled on stdout")
            output = stream.read()[filled:].decode()
            self.assertEqual(process.wait(timeout=10), 0, output)
            self.assertEqual(output.splitlines(), ["merge " + self.base,
                                                   "kstack-git merge-pr done " + self.base])
        finally:
            process.kill()
            process.wait()
            stream.close()
            os.close(lock)

    def test_merge_rejects_corrupt_log_tail_after_pass(self):
        self.fake_gh()
        self.start_job()
        self.verdict()
        log = self.log_dir() / "job.jsonl"
        good = log.read_bytes()
        for tail, message in ((b'{"event":"test"', "log"), (b"[" * 100000 + b"\n", "log: malformed")):
            with self.subTest(tail=tail[:20]):
                log.write_bytes(good + tail)
                self.refused(message)

    def test_documented_merge_recipe_with_logged_approval(self):
        text = (ROOT / "skills/kstack-finish/SKILL.md").read_text()
        recipe = re.search(r"`(kstack-git merge-pr [^`]+)`", text)[1]
        substitutions = {"JOB": "job", "ID": "owner", "OWNER/REPO": "o/r", "N": "7",
                         "<verified-head>": self.base, "<allowed-method>": "merge"}
        command = [substitutions.get(arg, arg) for arg in shlex.split(recipe)[1:]]
        self.fake_gh()
        self.start_job(approve=())
        self.verdict()
        self.cli(*command, "--timeout-seconds", "2", outcome="error", contains="permission")
        self.assertEqual(self.api_calls(), [])
        self.log("approve", "job", "--by", "lead", "--pr", "7")
        self.cli(*command, "--timeout-seconds", "2", contains=self.base)
        self.assertTrue(json.loads(self.gh_state.read_text())["requested"])

    def test_merge_user_config_resolution(self):
        self.start_job(approve=())
        self.verdict()
        home_config = Path(self.env["HOME"]) / ".config"
        self.env["XDG_CONFIG_HOME"] = str(self.root / "xdg")  # distinct from the HOME fallback
        for location, path in (("override", Path(self.env["KSTACK_CONFIG"])),
                               ("xdg", self.root / "xdg/kstack/config.json"),
                               ("home", home_config / "kstack/config.json")):
            with self.subTest(location=location):
                self.fake_gh()
                if location != "override":
                    self.env.pop("KSTACK_CONFIG", None)
                if location == "home":
                    self.env.pop("XDG_CONFIG_HOME")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('{"finish":{"allow_merge":true}}')
                self.merge_cli()
                path.unlink()

    def test_merge_rejects_changes_during_poll(self):
        changed = self.commit("changed-head", "not the verified PR head")
        self.start_job()
        self.verdict()
        for change, message in ((dict(poll_head=changed), "head/base changed"),
                                (dict(poll_base="other-base"), "head/base changed"),
                                (dict(poll_state="CLOSED"), "closed without merge")):
            with self.subTest(change=change):
                self.fake_gh(**change)
                self.merge_cli(outcome="error", contains=message)
                self.assertTrue(json.loads(self.gh_state.read_text())["requested"])
                self.assertEqual(len(self.api_calls()), 3)

    def assert_unproven(self, tip, mappings, *extra):
        """Each (API mapping, via-head) leaves the worker branch and its config alone."""
        self.git("config", "branch.worker.note", "preserve with branch")
        before = self.branch_config("worker")
        for mapping, via in mappings:
            with self.subTest(mapping=mapping, via=via):
                self.fake_gh(**mapping)
                self.local_delete(expect=tip, extra=("--pr", "7", *(("--via-head", via) if via else ()),
                                                     "--config-digest", self.config_digest(), *extra),
                                  outcome="retained", contains="PR merge mapping unproven"
                                  if via != self.base else "not an ancestor of via-head")
                self.assertEqual(self.tip("worker"), tip)
                self.assertEqual(self.branch_config("worker"), before)

    def test_negative_pr_merge_mappings_retain_unique_branch(self):
        self.git("switch", "-c", "worker")
        tip = self.commit("unique", "unmerged worker change")
        self.git("switch", "main")
        self.assert_unproven(tip, [(mapping, None) for mapping in (
            dict(head=tip, merge=self.base, initial="OPEN"),
            dict(head=tip, merge=self.base, initial="CLOSED"),
            dict(head=self.base, merge=self.base, initial="MERGED"),
            dict(head=tip, merge=tip, initial="MERGED"))])

    def test_merge_timeout_and_ancestry_failure(self):
        self.fake_gh(polls=100)
        self.start_job()
        self.verdict()
        self.merge_cli("--timeout-seconds", "0.2", outcome="error", contains="timeout")
        unmerged = self.commit("unmerged", "not on remote")
        self.fake_gh(merge=unmerged)
        self.merge_cli(outcome="error", contains="merge SHA not on fetched base")
        self.assertIn("merge " + unmerged, self.last_stdout.splitlines())
        self.fake_gh(head=unmerged)
        self.verdict(unmerged)
        self.merge_cli(head=unmerged, outcome="error", contains="verified head not on fetched base")

    def prepare_squash_delivery_with_worker(self):
        self.git("switch", "-c", "worker")
        tip = self.commit("worker", "reviewed worker commit\n")
        self.git("switch", "-c", "delivery")
        head = self.commit("integration", "frozen delivery integration\n")
        self.git("switch", "main")
        self.git("merge", "--squash", "delivery")
        self.git("commit", "-m", "squashed delivery")
        merge = self.tip()
        self.git("push", "origin", "main")
        self.assertEqual(self.git("merge-base", "--is-ancestor", tip, "main", check=False).returncode, 1)
        self.git("config", "branch.worker.note", "owned worker config")
        return tip, head, merge, self.config_digest()

    def test_squash_worker_deletion_via_frozen_delivery_head(self):
        tip, head, merge, digest = self.prepare_squash_delivery_with_worker()
        self.fake_gh(head=head, merge=merge, initial="MERGED")
        self.local_delete(expect=tip, extra=("--pr", "7", "--config-digest", digest),
                          outcome="retained", contains="PR merge mapping unproven")
        self.local_delete(expect=tip, extra=("--pr", "7", "--via-head", head,
                                           "--config-digest", digest))
        self.assert_absent_ref()
        self.assertEqual(self.branch_config("worker"), ())
        self.assertEqual(self.tip("delivery"), head)
        self.assertEqual(self.tip("main"), merge)

    def test_worker_via_head_requires_each_link_in_merge_chain(self):
        tip, head, merge, _ = self.prepare_squash_delivery_with_worker()
        self.assert_unproven(tip, [
            (dict(head=head, merge=merge, initial="OPEN"), head),
            (dict(head=head, merge=merge, initial="CLOSED"), head),
            (dict(head=tip, merge=merge, initial="MERGED"), head),
            (dict(head=head, merge=head, initial="MERGED"), head),
            (dict(head=self.base, merge=merge, initial="MERGED"), self.base)])

    def test_via_head_requires_and_checks_pr_even_for_integrated_tip(self):
        self.git("branch", "worker")
        self.local_delete(extra=("--via-head", self.base), outcome="error", contains="requires --pr")
        self.fake_gh(initial="OPEN")
        self.local_delete(extra=("--pr", "7", "--via-head", self.base),
                          outcome="retained", contains="PR merge mapping unproven")
        self.assertEqual(self.tip("worker"), self.base)

    def test_squash_mapping_allows_local_deletion_and_merge(self):
        self.git("switch", "-c", "worker")
        tip = self.commit("worker", "worker unique commit")
        self.git("switch", "main")
        self.git("merge", "--squash", "worker")
        self.git("commit", "-m", "squashed")
        merge = self.tip()
        self.git("push", "origin", "main")
        self.fake_gh(head=tip, merge=merge)
        self.start_job()
        self.verdict(tip)
        self.merge_cli(head=tip, method="squash", contains=merge)
        self.fake_gh(head=tip, merge=merge, initial="MERGED")
        self.local_delete(expect=tip, extra=("--pr", "7"))
        self.assert_absent_ref()


class ScriptInterfaceTests(unittest.TestCase):
    def test_help_and_bad_arguments_have_a_final_line(self):
        for args, code, pattern in (
                (["--help"], 0, r" done help$"), (["delete-local-branch", "--help"], 0, r" done help$"),
                ([], 2, ""), (["nonsense"], 2, ""), (["merge-pr"], 2, ""), (["merge-pr", "--pr", "0"], 2, "")):
            with self.subTest(args=args), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(kg.main(args), code)
                line = out.getvalue().splitlines()[-1]
                self.assertRegex(line, pattern or r"^kstack-git \S+ error .+")


if __name__ == "__main__":
    unittest.main()
