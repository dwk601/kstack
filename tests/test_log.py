"""kstack-log: the append-only job decision log, isolated by HOME."""
import contextlib
import fcntl
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).resolve().parents[1] / "skills/kstack-swarm/scripts/kstack-log"
HEAD, BASE = "a" * 40, "b" * 40


class LogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="kstack-log-")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(os.environ, HOME=str(self.home))
        self.path = self.home / ".local/state/kstack/job.jsonl"

    def popen(self, *args):
        return subprocess.Popen([sys.executable, "-B", str(SCRIPT), *args], env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def log(self, *args, ok=True):
        self.assertTrue(SCRIPT.is_file(), "kstack-log helper absent")
        process = self.popen(*args)
        out, err = process.communicate(timeout=30)
        self.assertEqual(process.returncode, 0 if ok else 2, str(args) + out + err)
        self.assertNotIn("Traceback", err)
        return out

    def refused(self, *args):
        before = self.path.read_bytes() if self.path.is_file() else None
        self.log(*args, ok=False)
        self.assertEqual(self.path.read_bytes() if self.path.is_file() else None, before, args)

    def records(self):
        return [json.loads(line) for line in self.log("show", "job").splitlines()]

    def start(self):
        self.log("start", "job", "--lead", "lead", "--repo", "o/r")

    def agent(self, name, parent="lead", role="workers", job="job"):
        return ("agent", job, "--id", name, "--parent", parent, "--role", role, "--task", "t")

    def proof(self, *testers, **changes):
        fields = dict(pr="1", head=HEAD, base_ref="main", base_sha=BASE, result="PASS", evidence="checks")
        fields.update(changes)
        args = ["test", "job"]
        for key, value in fields.items():
            if value is not None:
                args += ["--" + key.replace("_", "-"), value]
        for tester in testers:
            args += ["--tester", tester]
        return args

    def test_log_registration_and_immutable_ownership(self):
        self.refused("show", "job")
        self.start()
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o700)
        self.refused("start", "job", "--lead", "other")
        self.refused(*self.agent("child", parent="later"))  # no forward references or cycles
        self.refused(*self.agent("self", parent="self"))
        self.log(*self.agent("owner"))
        self.log(*self.agent("helper", parent="owner"))
        self.log(*self.agent("tester", role="verifiers"))
        self.refused(*self.agent("owner"))
        self.refused(*self.agent("lead"))
        self.refused("decision", "job", "--by", "ghost", "--text", "x")
        self.refused("decision", "job", "--by", "lead", "--text", "")
        self.log("decision", "job", "--by", "helper", "--text", "split")
        self.refused("owner", "job", "--pr", "1", "--agent", "ghost")
        self.refused("owner", "job", "--pr", "0", "--agent", "owner")
        self.log("owner", "job", "--pr", "1", "--agent", "owner")
        self.refused("owner", "job", "--pr", "1", "--agent", "tester")
        self.refused("owner", "job", "--pr", "1", "--agent", "owner")
        self.log("author", "job", "--pr", "1", "--agent", "helper")
        self.refused("author", "job", "--pr", "1", "--agent", "ghost")
        self.refused("approve", "job", "--by", "owner", "--pr", "1")
        self.refused("approve", "job", "--by", "lead")
        self.refused("approve", "job", "--by", "lead", "--pr", "1", "--pr", "1")
        self.log("approve", "job", "--by", "lead", "--pr", "1", "--pr", "2")
        self.refused("approve", "job", "--by", "lead", "--pr", "2")
        self.refused("approve", "job", "--by", "lead", "--pr", "2", "--pr", "3")
        self.log("approve", "job", "--by", "lead", "--pr", "3")
        self.refused(*self.proof("ghost"))
        self.refused(*self.proof())
        self.refused(*self.proof("tester", head="abc"))
        self.refused(*self.proof("tester", result="OK"))
        self.log(*self.proof("tester"))
        self.log(*self.proof("tester", pr=None))
        records = self.records()
        self.assertEqual([r["event"] for r in records],
                         ["start", "agent", "agent", "agent", "decision", "owner", "author",
                          "approve", "approve", "test", "test"])
        self.assertEqual({r["job"] for r in records}, {"job"})
        self.assertEqual({r["v"] for r in records}, {1})
        self.assertEqual((records[7]["prs"], records[7]["source"]), ([1, 2], "chat"))
        self.assertIsNone(records[-1]["pr"])

    def test_log_concurrent_appends_are_complete_and_ordered(self):
        self.assertTrue(SCRIPT.is_file(), "kstack-log helper absent")
        self.start()
        texts = ["note-%d-" % i + "x" * 20000 for i in range(12)]
        writers = [self.popen("decision", "job", "--by", "lead", "--text", text) for text in texts]
        for writer in writers:
            out, err = writer.communicate(timeout=60)
            self.assertEqual(writer.returncode, 0, out + err)
        records = self.records()
        self.assertEqual(sorted(r["text"] for r in records[1:]), sorted(texts))
        self.assertEqual([r["at"] for r in records], sorted(r["at"] for r in records))

    def test_log_rejects_unsafe_names_symlinks_and_corrupt_tail(self):
        for name in ("", "..", "../x", "a/b", "/abs", "a.b", "-x", "x" * 65):
            with self.subTest(name=name):
                self.log("start", "--lead", "lead", "--", name, ok=False)
        for bad in ("a/b", "", "x" * 65):
            self.log("start", "job", "--lead", bad, ok=False)
        for bad in ("norepo", "a/b/c", "o/..", ""):
            self.log("start", "job", "--lead", "lead", "--repo", bad, ok=False)
        self.assertFalse(self.path.exists())
        self.start()
        self.log(*self.agent("tester", role="verifiers"))
        self.log(*self.agent("owner"))
        self.log("owner", "job", "--pr", "1", "--agent", "owner")
        self.log(*self.proof("tester"))
        good = self.path.read_bytes()
        last = json.loads(good.splitlines()[-1])
        line = lambda **changes: json.dumps(dict(last, **changes)).encode() + b"\n"
        tails = (b'{"v":1,"event":"te', good.splitlines()[-1], b"\n", b"not json\n", b"[]\n",
                 line(v=True), line(v=2), line(job="other"), line(event="unknown"), line(pr=True),
                 line(pr="1"), line(head="abc"), line(testers="tester"), line(extra=1),
                 line(at="yesterday"), good.splitlines()[0] + b"\n",
                 line()[:-2] + b',"result":"FAIL"}\n', b"\xff\n", b"[" * 100000 + b"\n")
        for tail in tails:
            with self.subTest(tail=tail[:40]):
                self.path.write_bytes(good + tail)
                self.refused("show", "job")
                self.refused("decision", "job", "--by", "lead", "--text", "x")
        self.path.write_bytes(b"")
        self.refused("show", "job")
        target = self.home / "elsewhere"
        target.write_bytes(good)
        self.path.unlink()
        self.path.symlink_to(target)
        self.log("show", "job", ok=False)
        self.log("decision", "job", "--by", "lead", "--text", "x", ok=False)
        self.log("start", "job", "--lead", "lead", ok=False)
        self.assertEqual(target.read_bytes(), good)
        self.path.unlink()
        os.mkfifo(str(self.path))
        self.log("show", "job", ok=False)

    def test_log_roles_bind_owners_and_testers(self):
        self.start()
        for role in ("fixer", "lead", "Workers", "owner"):
            with self.subTest(role=role):
                self.refused(*self.agent("x", role=role))
        for role in ("planner", "plan_critic", "workers", "reviewer", "verifiers"):
            self.log(*self.agent(role, role=role))
        for agent in ("lead", "planner", "plan_critic", "reviewer", "verifiers"):
            with self.subTest(owner=agent):
                self.refused("owner", "job", "--pr", "1", "--agent", agent)
        self.refused(*self.proof("reviewer"))  # no owner for the PR yet
        self.log("owner", "job", "--pr", "1", "--agent", "workers")
        for tester in ("lead", "planner", "plan_critic", "workers"):
            with self.subTest(tester=tester):
                self.refused(*self.proof(tester))
                self.refused(*self.proof("reviewer", tester, pr=None))
        self.log(*self.proof("reviewer", "verifiers"))
        self.log("author", "job", "--pr", "1", "--agent", "lead")

    def test_log_one_job_owns_each_repo_pr(self):
        self.start()
        self.log(*self.agent("owner"))
        self.log("owner", "job", "--pr", "1", "--agent", "owner")
        for job, repo in (("two", "O/R"), ("other", "other/r")):
            self.log("start", job, "--lead", "lead", "--repo", repo)
            self.log(*self.agent("owner", job=job))
        second = self.path.with_name("two.jsonl")
        before = second.read_bytes()
        self.log("owner", "two", "--pr", "1", "--agent", "owner", ok=False)
        self.assertEqual(second.read_bytes(), before)
        self.log("owner", "two", "--pr", "2", "--agent", "owner")
        self.log("owner", "other", "--pr", "1", "--agent", "owner")
        broken = self.path.with_name("broken.jsonl")
        for make in (lambda: broken.write_bytes(b"junk\n"), lambda: broken.symlink_to(self.path)):
            make()
            process = self.popen("owner", "job", "--pr", "3", "--agent", "owner")
            out, err = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 2, out + err)
            self.assertIn(str(broken), err)
            broken.unlink()
        self.log("owner", "job", "--pr", "3", "--agent", "owner")

    def test_log_show_releases_its_lock_before_printing(self):
        self.start()
        for _ in range(3):
            self.log("decision", "job", "--by", "lead", "--text", "x" * 100000)
        stalled = self.popen("show", "job")  # nobody reads: the pipe fills
        try:
            self.assertTrue(stalled.stdout.read(1))
            writer = self.popen("decision", "job", "--by", "lead", "--text", "y")
            try:
                out, err = writer.communicate(timeout=8)
            finally:
                writer.kill()
                writer.wait()
            self.assertEqual(writer.returncode, 0, out + err)
        finally:
            stalled.kill()
            stalled.communicate()

    def load(self):
        loader = importlib.machinery.SourceFileLoader("kstack_log_wait", str(SCRIPT))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        return module

    def test_log_owner_refused_when_sibling_listing_fails(self):
        self.start()
        self.log(*self.agent("owner"))
        before, module = self.path.read_bytes(), self.load()

        def failing(real):
            def call(path=".", *args, **kwargs):
                if not isinstance(path, int) and Path(path) == self.path.parent:
                    raise PermissionError("injected listing failure")
                return real(path, *args, **kwargs)
            return call

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}), \
                mock.patch.object(os, "scandir", failing(os.scandir)), \
                mock.patch.object(os, "listdir", failing(os.listdir)), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = module.main(["owner", "job", "--pr", "1", "--agent", "owner"])
        self.assertEqual((code, self.path.read_bytes()), (2, before))
        self.assertIn("injected listing failure", err.getvalue())

    def test_log_owner_assignment_takes_the_directory_lock(self):
        self.start()
        self.log(*self.agent("owner"))
        before, module = self.path.read_bytes(), self.load()
        module.LOCK_WAIT = 0.2
        fd = os.open(self.path.parent, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            with mock.patch.dict(os.environ, {"HOME": str(self.home)}), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                code = module.main(["owner", "job", "--pr", "1", "--agent", "owner"])
        finally:
            os.close(fd)
        self.assertEqual((code, self.path.read_bytes()), (2, before))
        self.assertIn("timeout", err.getvalue())

    def test_log_lock_wait_is_bounded(self):
        self.start()
        module = self.load()
        self.assertLessEqual(getattr(module, "LOCK_WAIT", float("inf")), 30)
        module.LOCK_WAIT = 0.2
        with self.path.open() as held, mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            fcntl.flock(held, fcntl.LOCK_EX)
            for args in (["show", "job"], ["decision", "job", "--by", "lead", "--text", "x"]):
                with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(module.main(args), 2)
                    self.assertIn("timeout", err.getvalue())


if __name__ == "__main__":
    unittest.main()
