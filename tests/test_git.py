"""Merge gate, job log and deletion guards: real Git, file:// remote and a fake `gh`."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

SKILLS = Path(__file__).resolve().parents[1] / "skills"
KSTACK_GIT = SKILLS / "kstack-finish/scripts/kstack-git"
KSTACK_LOG = SKILLS / "kstack-swarm/scripts/kstack-log"
FAKE_GH = """
import json, os, sys
from pathlib import Path
path = Path(os.environ["FAKE_GH"])
pr = json.loads(path.read_text())
if sys.argv[1:3] == ["pr", "merge"]:
    pr["merges"].append(sys.argv[3:])
    pr["state"] = "OPEN" if pr["hold"] or pr["reject"] else "MERGED"
    pr.update(pr["after"])  # what the confirmation poll sees
    path.with_suffix(".tmp").write_text(json.dumps(pr))
    path.with_suffix(".tmp").replace(path)
    sys.exit("rejected" if pr["reject"] else 0)
found = dict(state=pr["state"], headRefOid=pr["head"], baseRefName=pr["base"],
             baseRef=dict(target=dict(oid=pr["tip"])), mergeCommit=dict(oid=pr["merge"]))
if sys.argv[1] == "api":
    found["number"] = int(sys.argv[-1].split("=")[1])
    found = dict(data=dict(repository=dict(nameWithOwner="o/r", pullRequest=found)))
print(json.dumps(found))
"""


class Sandbox(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo, self.bin = self.root / "repo", self.root / "bin"
        self.repo.mkdir()
        self.bin.mkdir()
        (self.bin / "gh").write_text("#!" + sys.executable + FAKE_GH)
        (self.bin / "gh").chmod(0o755)
        home = self.root / "home"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(
            HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"), LC_ALL="C",
            KSTACK_CONFIG=str(self.root / "config.json"), FAKE_GH=str(self.root / "gh.json"),
            PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
            GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file",
            GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        self.git("init", "--initial-branch=main")
        (self.repo / ".gitignore").write_text("ignored\n")
        self.git("add", ".gitignore")
        self.base = self.commit("product.md")
        self.git("init", "--bare", self.root / "remote.git")
        self.git("remote", "add", "origin", (self.root / "remote.git").as_uri())
        self.git("push", "origin", "main")

    def run_cmd(self, *args):
        return subprocess.run([str(a) for a in args], cwd=self.repo, env=self.env,
                              capture_output=True, text=True, timeout=30)

    def git(self, *args):
        result = self.run_cmd("git", *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, name):
        (self.repo / name).write_text(name)
        self.git("add", "--force", name)
        self.git("commit", "-m", name)
        return self.git("rev-parse", "HEAD")

    def script(self, *args, code=0, reason=""):
        """Run kstack-git, check its exit status and result line, return the last word."""
        result = self.run_cmd(sys.executable, "-B", KSTACK_GIT, *args)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(reason, result.stdout.splitlines()[-1])
        return result.stdout.split()[-1]

    def kept(self, reason, *args):
        self.script(*args, code=3, reason=reason)

    def log(self, *args, code=0):
        result = self.run_cmd(sys.executable, "-B", KSTACK_LOG, *args)
        self.assertEqual(result.returncode, code, result.stderr)

    def agent(self, name, parent="lead", role="workers", job="job", code=0):
        self.log("agent", job, "--id", name, "--parent", parent,
                 "--role", role, "--task", "t", code=code)

    def start(self, job="job"):
        self.log("start", job, "--lead", "lead", "--repo", "o/r")
        self.agent("owner", job=job)
        self.agent("tester", role="verifiers", job=job)
        if job == "job":
            self.log("owner", job, "--pr", 7, "--agent", "owner")

    def verdict(self, result="PASS", testers=("tester",), pr=7, head=None):
        self.log("test", "job", *(("--pr", pr) if pr else ()), "--head", head or self.base,
                 "--base-ref", "main", "--base-sha", self.base,
                 *[arg for tester in testers for arg in ("--tester", tester)],
                 "--result", result, "--evidence", "checks")

    def gh(self, **changes):
        state = dict(state="OPEN", head=self.base, base="main", tip=self.base,
                     merge=self.base, hold=False, reject=False, merges=[], after={})
        Path(self.env["FAKE_GH"]).write_text(json.dumps({**state, **changes}))

    def merges(self):
        return json.loads(Path(self.env["FAKE_GH"]).read_text())["merges"]

    def allow_merge(self):
        Path(self.env["KSTACK_CONFIG"]).write_text('{"finish": {"allow_merge": true}}')

    def merge_args(self, actor="owner", repo="o/r", pr=7, head=None, timeout=5):
        return ["merge-pr", "--job", "job", "--actor", actor, "--repo", repo, "--pr", pr,
                "--match-head", head or self.base, "--method", "merge",
                "--timeout-seconds", timeout]

    def refused(self, reason, **kwargs):
        result = self.run_cmd(sys.executable, "-B", KSTACK_GIT, *self.merge_args(**kwargs))
        self.assertEqual(self.merges(), [], "a merge was submitted")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(reason, result.stdout)

    def log_bytes(self, job="job"):
        return (Path(self.env["HOME"]) / ".local/state/kstack" / (job + ".jsonl")).read_bytes()

    def rejected(self, reason, *args):
        """A refused log command says why and leaves the log unchanged."""
        before = self.log_bytes(args[1])
        result = self.run_cmd(sys.executable, "-B", KSTACK_LOG, *args)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(reason, result.stderr)
        self.assertEqual(self.log_bytes(args[1]), before)

    def authorize_args(self, root, job="job", pr=7, provenance="user asked",
                       reviewer=None, verifiers=None):
        return ["authorize", job, "--root", root, "--origin", "conductor",
                "--provenance", provenance, "--pr", pr, "--head", self.base,
                "--base-ref", "main", "--base-sha", self.base,
                "--reviewer", reviewer or root + "-r",
                *[arg for v in verifiers or (root + "-v",) for arg in ("--verifier", v)]]

    def external_args(self, root, result="PASS", testers=None, **changes):
        pins = dict(by=root, pr=7, head=self.base, base_ref="main", base_sha=self.base)
        pins.update(changes)
        return ["external-test", "job",
                *[arg for k, v in pins.items() for arg in ("--" + k.replace("_", "-"), v)],
                *[arg for t in testers or (root + "-r", root + "-v") for arg in ("--tester", t)],
                "--result", result, "--evidence", "checks"]

    def external_pass(self, root):
        self.log(*self.authorize_args(root))
        self.log(*self.external_args(root))

    def author(self, agent):
        self.log("author", "job", "--pr", 7, "--agent", agent)

    def test_external_round_is_single_use(self):
        self.gh()
        self.start()
        self.author("lead")  # legacy jobs: every registered agent descends from an author
        self.agent("fresh", role="reviewer")
        self.allow_merge()
        for tester in ("tester", "fresh"):
            self.verdict(testers=(tester,))
            self.refused("independent")
        Path(self.env["KSTACK_CONFIG"]).unlink()
        legacy = self.log_bytes()
        self.external_pass("outside")
        self.refused("permission")
        self.log("approve", "job", "--by", "lead", "--pr", 7)
        self.refused("only the logged owner", actor="outside")
        self.script(*self.merge_args())
        self.assertEqual(len(self.merges()), 1)
        self.assertTrue(self.log_bytes().startswith(legacy))
        self.gh()  # GitHub still shows the PR as open
        self.refused("PASS")
        self.rejected("not the active", *self.external_args("outside"))
        for root, failure, reason in (("second", dict(reject=True), "merge refused"),
                                      ("third", dict(hold=True), "timeout")):
            self.external_pass(root)
            self.gh(**failure)
            self.script(*self.merge_args(timeout=2), code=2, reason=reason)
            self.assertEqual(len(self.merges()), 1)
            self.gh()
            self.refused("PASS")

    def test_external_log_refusals(self):
        self.start()
        self.agent("child", "owner", "reviewer")
        self.log(*self.authorize_args("old"))
        for ids in (dict(root="lead"), dict(root="owner"), dict(root="child"), dict(root="old"),
                    dict(root="new", reviewer="old-r"), dict(root="new", verifiers=("child",)),
                    dict(root="new", reviewer="new"), dict(root="new", verifiers=("new-r",)),
                    dict(root="new", verifiers=("v", "v")), dict(root="new", reviewer="bad id")):
            self.rejected("distinct and unused", *self.authorize_args(**ids))
        self.rejected("provenance", *self.authorize_args("new", provenance=" "))
        self.rejected("no owner", *self.authorize_args("new", pr=8))
        self.log("start", "local", "--lead", "lead")
        self.rejected("repo-backed", *self.authorize_args("new", job="local"))
        for parent in ("old", "old-r", "old-v"):
            self.rejected("start no agents", "agent", "job", "--id", "x", "--parent", parent,
                          "--role", "workers", "--task", "t")
        for tester in ("old-r", "old-v"):
            self.rejected("only through external-test", "test", "job", "--pr", 7,
                          "--head", self.base, "--base-ref", "main", "--base-sha", self.base,
                          "--tester", tester, "--result", "PASS", "--evidence", "e")
        for tester in ("old", "old-r"):
            self.rejected("owner must have role", "owner", "job", "--pr", 8, "--agent", tester)
        self.rejected("not the active", *self.external_args("old", by="lead"))
        self.rejected("not the active", *self.external_args("old", pr=8))
        for change in (dict(head="0" * 40), dict(base_ref="release"), dict(base_sha="0" * 40)):
            self.rejected("pins differ", *self.external_args("old", **change))
        for testers in (("old-r",), ("old-r", "old-v", "tester"), ("old", "old-v")):
            self.rejected("authorized set", *self.external_args("old", testers=testers))
        self.log(*self.external_args("old", result="FAIL"))
        self.rejected("already has a verdict", *self.external_args("old"))
        # kstack-git alone consumes, and replay rejects consuming anything but a current PASS.
        self.log("consume", "job", "--root", "old", "--pr", 7, code=2)
        path = Path(self.env["HOME"]) / ".local/state/kstack/job.jsonl"
        forged = dict(event="consume", at="2000-01-01T00:00:00Z", root="old", pr=7)
        path.write_bytes(path.read_bytes() + json.dumps(forged).encode() + b"\n")
        self.rejected("no current external PASS", "decision", "job", "--by", "lead", "--text", "t")

    def test_external_proof_is_voided(self):
        self.gh()
        self.start()
        self.allow_merge()
        for root, late in (("a", "a"), ("b", "b-v")):
            self.external_pass(root)
            self.author(late)
            self.refused("independent")
        for root, early in (("i", "i"), ("j", "j-r")):  # authored before the verdict
            self.log(*self.authorize_args(root))
            self.author(early)
            self.rejected("already an author", *self.external_args(root))
        self.verdict()
        self.log(*self.authorize_args("c"))  # voids the ordinary PASS
        self.refused("PASS")
        self.log(*self.external_args("c"))
        self.log(*self.authorize_args("d"))  # and the earlier external one
        self.refused("PASS")
        self.rejected("not the active", *self.external_args("c"))
        self.log(*self.external_args("d", result="BLOCKED"))
        self.refused("PASS")
        self.external_pass("e")
        self.author("lead")
        self.verdict()  # supersedes, without falling back to the external PASS
        self.refused("independent")
        for number, (result, pr) in enumerate((("FAIL", 7), ("BLOCKED", 7),
                                               ("FAIL", None), ("BLOCKED", None))):
            root = "f%d" % number
            self.external_pass(root)
            self.verdict(result, pr=pr)
            self.refused("PASS")
        self.log(*self.authorize_args("g"))
        self.verdict("FAIL", pr=None)  # voids a pending authorization too
        self.rejected("not the active", *self.external_args("g"))
        self.external_pass("h")
        other = self.commit("moved")
        self.gh(head=other)
        self.refused("matched head")
        self.refused("PASS", head=other)
        for change in (dict(tip=other), dict(base="release")):
            self.gh(**change)
            self.refused("PASS")

    def test_merge_authority(self):
        self.gh()
        self.start()
        self.verdict()
        self.refused("permission")
        self.log("approve", "job", "--by", "owner", "--pr", 7, code=2)
        self.refused("permission")
        self.log("approve", "job", "--by", "lead", "--pr", 7)
        for actor in ("lead", "tester"):
            self.refused("only the logged owner", actor=actor)
        self.refused("repository", repo="other/r")
        self.script(*self.merge_args())
        self.assertEqual(self.merges(), [["7", "--repo", "o/r", "--merge",
                                          "--match-head-commit", self.base]])
        # The named approval does not cover another PR; standing user permission does.
        self.gh()
        self.log("owner", "job", "--pr", 8, "--agent", "owner")
        self.refused("permission", pr=8)
        Path(self.env["KSTACK_CONFIG"]).write_text('{"finish": {"allow_merge": 1}}')
        self.refused("permission", pr=8)
        self.allow_merge()
        self.refused("PASS", pr=8)  # only PR 7 has a PASS
        self.verdict(pr=8)
        self.script(*self.merge_args(pr=8))

    def test_current_independent_pass(self):
        self.gh()
        self.start()
        self.allow_merge()
        self.verdict(pr=None)  # a local-only PASS authorizes no PR
        self.refused("PASS")
        for result, pr in (("FAIL", 7), ("BLOCKED", 7), ("FAIL", None)):
            self.verdict()
            self.verdict(result, pr=pr)
            self.refused("PASS")
        self.verdict()
        other = self.commit("moved")
        self.gh(head=other)
        self.refused("matched head")
        self.refused("PASS", head=other)
        for change, reason in ((dict(tip=other), "PASS"), (dict(base="release"), "PASS"),
                               (dict(state="CLOSED"), "not OPEN")):
            self.gh(**change)
            self.refused(reason)
        self.gh()
        self.agent("child", "owner", "reviewer")
        self.agent("grandchild", "child", "reviewer")
        self.agent("writer", role="reviewer")
        self.agent("writer-child", "writer", "reviewer")
        self.log("author", "job", "--pr", 7, "--agent", "writer")
        for tester in ("child", "grandchild", "writer", "writer-child"):
            self.verdict(testers=(tester,))
            self.refused("independent")
        self.verdict(testers=("tester", "child"))
        self.refused("independent")
        self.agent("late", role="reviewer")
        self.verdict(testers=("late",))
        self.log("author", "job", "--pr", 7, "--agent", "late")
        self.refused("independent")
        self.verdict()
        for change, reason in ((dict(merge=other), "not on fetched base"),
                               (dict(after=dict(head=other)), "head/base changed"),
                               (dict(after=dict(base="release")), "head/base changed")):
            self.gh(**change)
            self.script(*self.merge_args(), code=2, reason=reason)
        self.gh()
        self.script(*self.merge_args())
        self.gh(head=other)  # the merge SHA reaches the base, the verified head never does
        self.verdict(head=other)
        self.script(*self.merge_args(head=other), code=2,
                    reason="verified head not on fetched base")

    def test_serial_merge(self):
        self.gh(hold=True)  # the first merge stays unconfirmed
        self.start()
        self.agent("owner2")
        self.log("owner", "job", "--pr", 8, "--agent", "owner2")
        self.verdict()
        self.verdict(pr=8)
        self.allow_merge()
        command = [sys.executable, "-B", KSTACK_GIT, *self.merge_args(timeout=20)]
        first = subprocess.Popen([str(a) for a in command], cwd=self.repo, env=self.env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 10
            while not self.merges():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.05)
            self.script(*self.merge_args(actor="owner2", pr=8, timeout=1),
                        code=2, reason="timeout")
            self.assertEqual([merge[0] for merge in self.merges()], ["7"])
            self.assertIsNone(first.poll(), "the first merge should still be pending")
        finally:
            first.kill()
            first.communicate()

    def test_log_ownership(self):
        self.start()
        self.agent("owner2")
        logs = Path(self.env["HOME"]) / ".local/state/kstack"
        before = (logs / "job.jsonl").read_bytes()
        self.log("owner", "job", "--pr", 7, "--agent", "owner2", code=2)
        self.log("owner", "job", "--pr", 8, "--agent", "tester", code=2)
        self.agent("orphan", parent="ghost", code=2)
        for tester in ("ghost", "owner"):
            self.log("test", "job", "--pr", 7, "--head", self.base, "--base-ref", "main",
                     "--base-sha", self.base, "--tester", tester, "--result", "PASS",
                     "--evidence", "e", code=2)
        self.assertEqual((logs / "job.jsonl").read_bytes(), before)
        self.start("rival")
        self.log("owner", "rival", "--pr", 7, "--agent", "owner", code=2)
        self.gh()
        self.verdict()
        self.allow_merge()
        good = (logs / "job.jsonl").read_bytes()
        (logs / "forged.jsonl").write_bytes(good)
        self.refused("another job")
        (logs / "forged.jsonl").write_text("junk\n")
        self.refused("cannot check sibling")
        (logs / "forged.jsonl").unlink()
        (logs / "job.jsonl").write_bytes(good + b'{"event":')
        self.refused("unterminated")

    def test_branch_cleanup(self):
        self.git("switch", "-c", "worker")
        tip = self.commit("work")
        self.git("push", "origin", "worker")
        self.git("switch", "main")
        remote = ["delete-remote-branch", "--remote", "origin", "--branch", "worker", "--expect"]
        local = ["delete-local-branch", "--branch", "worker", "--base", "origin/main", "--expect"]
        self.kept("tip changed", *remote, self.base)
        self.assertIn(tip, self.git("ls-remote", "origin", "refs/heads/worker"))
        self.kept("tip changed", *local, self.base)
        self.kept("unmerged", *local, tip)
        merged = dict(state="MERGED", head=tip)
        for mapping, via, reason in (
                (dict(head=tip), (), "mapping unproven"),  # still open
                (dict(merged, head=self.base), (), "mapping unproven"),
                (dict(merged, merge=tip), (), "mapping unproven"),  # merge SHA not on base
                (dict(merged, head=self.base), ("--via-head", self.base), "not an ancestor")):
            self.gh(**mapping)
            self.kept(reason, *local, tip, "--pr", 7, *via)
        self.assertEqual(self.git("rev-parse", "worker"), tip)
        self.git("merge", "--ff-only", "worker")
        self.git("push", "origin", "main")
        marker = self.repo / ".git/MERGE_HEAD"
        marker.write_text(tip)
        self.kept("operation marker", *local, tip)
        marker.unlink()
        self.git("config", "branch.worker.note", "owned")
        digest = self.script("snapshot-branch-config", "--branch", "worker")
        self.git("config", "branch.worker.note", "changed by someone else")
        self.kept("config digest", *local, tip, "--config-digest", digest)
        self.assertEqual(self.git("config", "branch.worker.note"), "changed by someone else")
        self.git("branch", "worker", tip)
        digest = self.script("snapshot-branch-config", "--branch", "worker")
        self.script(*local, tip, "--config-digest", digest)
        self.assertEqual(self.git("branch", "--list", "worker"), "")
        self.assertNotIn("branch.worker", self.git("config", "--local", "--list"))
        self.git("symbolic-ref", "refs/heads/alias", "refs/heads/main")
        self.kept("symbolic ref", "delete-local-branch", "--branch", "alias",
                  "--expect", tip, "--base", "origin/main")
        self.assertEqual(self.git("rev-parse", "main"), tip)
        self.script(*remote, tip)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/worker"), "")

    def test_worktree_cleanup(self):
        path = self.root / "verifier"
        self.git("worktree", "add", "--detach", path, self.base)
        remove = ["remove-worktree", "--path", path, "--expect-head"]
        self.kept("HEAD changed", *remove, "0" * 40)
        for name in ("untracked", "ignored"):
            (path / name).write_text("unrecorded")
            self.kept("dirty or ignored", *remove, self.base)
            self.assertTrue((path / name).exists())
            (path / name).unlink()
        self.git("worktree", "lock", path)
        self.kept("locked worktree", *remove, self.base)
        self.assertTrue(path.exists())
        self.git("worktree", "unlock", path)
        (self.root / "alias").symlink_to(path)
        self.kept("not a registered", "remove-worktree", "--path", self.root / "alias")
        self.assertTrue(path.exists())
        self.script(*remove, self.base)
        self.assertFalse(path.exists())
        self.git("worktree", "add", "-b", "busy", path, self.base)
        self.kept("associated", "delete-local-branch", "--branch", "busy",
                  "--expect", self.base, "--base", "origin/main")
        self.assertEqual(self.git("rev-parse", "busy"), self.base)

    def test_scratch_cleanup(self):
        scratch = self.root / "scratch"
        scratch.mkdir()
        note, outside = scratch / "note", self.root / "outside"
        note.write_text("recorded")
        outside.write_text("unrelated")
        digest = self.script("scratch-digest", "--path", note)

        def delete(path, root=scratch):
            return ["delete-scratch", "--path", path, "--root", root, "--expect", digest]

        note.write_text("changed since")
        self.kept("digest changed", *delete(note))
        note.write_text("recorded")
        self.kept("not strictly contained", *delete(outside))
        (scratch / "link").symlink_to(outside)
        self.kept("symlink", *delete(scratch / "link"))
        (self.root / "alias").symlink_to(scratch)
        self.kept("symlink owned root", *delete(self.root / "alias/note", self.root / "alias"))
        (scratch / "hop").symlink_to(self.root)
        digest = self.script("scratch-digest", "--path", outside)
        self.kept("changed directory", *delete(scratch / "hop/outside"))
        digest = self.script("scratch-digest", "--path", self.repo / "product.md")
        self.kept("tracked", *delete(self.repo / "product.md", self.repo))
        for survivor in (note, outside, scratch / "link", self.repo / "product.md"):
            self.assertTrue(survivor.exists(), survivor)
        digest = self.script("scratch-digest", "--path", note)
        self.script(*delete(note))
        self.assertFalse(note.exists())
        tracked = self.repo / "product.md"
        digest = self.script("scratch-digest", "--path", tracked)
        (self.repo / ".git/index").write_bytes(b"corrupt")
        self.script(*delete(tracked, self.repo), code=2, reason="cannot prove untracked scratch")
        self.assertEqual(tracked.read_text(), "product.md")

    def test_safe_sync(self):
        self.git("switch", "-c", "delivered")
        delivered = self.commit("ignored")
        self.git("push", "origin", "HEAD:main")
        self.git("switch", "main")
        sync = ["sync-local", "--base", "main"]
        (self.repo / "ignored").write_text("unique local data")
        self.kept("overwritten", *sync)
        self.assertEqual((self.repo / "ignored").read_text(), "unique local data")
        (self.repo / "ignored").unlink()
        (self.repo / "dirty").write_text("unknown")
        self.kept("dirty", *sync)
        (self.repo / "dirty").unlink()
        self.git("switch", "-c", "other")
        self.kept("non-base", *sync)
        self.assertEqual(self.git("rev-parse", "other", "main").split(), [self.base] * 2)
        self.git("switch", "main")
        self.script(*sync)
        self.assertEqual(self.git("rev-parse", "HEAD"), delivered)


if __name__ == "__main__":
    unittest.main()
