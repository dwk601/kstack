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
    if pr.pop("reject", False):  # refuse this submission only
        path.write_text(json.dumps(pr))
        sys.exit("rejected")
    pr["merges"].append(sys.argv[3:])
    pr["state"] = "OPEN" if pr["hold"] else "MERGED"
    pr.update(pr["after"])  # what the confirmation poll sees
    path.with_suffix(".tmp").write_text(json.dumps(pr))
    path.with_suffix(".tmp").replace(path)
    sys.exit()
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

    def agent(self, name, parent="lead", role="workers", job="job", code=0, task="t"):
        self.log("agent", job, "--id", name, "--parent", parent,
                 "--role", role, "--task", task, code=code)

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
                     merge=self.base, hold=False, merges=[], after={})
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

    def test_outside_testers_for_an_authoring_lead(self):
        self.gh(reject=True)
        self.start()
        self.allow_merge()
        self.log("author", "job", "--pr", 7, "--agent", "lead")
        self.agent("lookalike", role="reviewer",  # the marker's printable text is not the marker
                   task="[started outside this job; parent is only an anchor] user")
        for tester in ("tester", "lookalike"):
            self.verdict(testers=(tester,))
            self.refused("independent")
        self.agent("outside", "outside:user, separate session", "reviewer")
        self.agent("child", "outside", "verifiers")
        self.verdict(testers=("outside", "child"))
        self.refused("merge refused")
        self.script(*self.merge_args())  # same verdict, nothing was used up
        self.gh()
        self.log("author", "job", "--pr", 7, "--agent", "outside")
        self.verdict(testers=("child",))
        self.refused("independent")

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
        self.agent("blank", parent="outside: ", code=2)
        self.agent("blank", parent="outside:user", task=" ", code=2)
        self.agent("tester", parent="outside:user", code=2)
        self.assertEqual((logs / "job.jsonl").read_bytes(), before)
        self.start("rival")
        self.log("owner", "rival", "--pr", 7, "--agent", "owner", code=2)
        self.gh()
        self.allow_merge()
        forged = dict(event="agent", at="2026-01-01T00:00:00Z", id="forged", parent="owner",
                      role="reviewer", task="[started outside this job; parent is only an anchor]\0user\0t")
        with (logs / "job.jsonl").open("a") as log:  # the marker counts only under the lead
            log.write(json.dumps(forged) + "\n")
        self.verdict(testers=("forged",))
        self.refused("independent")
        self.verdict()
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
