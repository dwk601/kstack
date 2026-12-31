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
_loader = importlib.machinery.SourceFileLoader("kstack_log", str(SCRIPT))
kl = importlib.util.module_from_spec(importlib.util.spec_from_loader("kstack_log", _loader))
_loader.exec_module(kl)
HEAD, BASE = "a" * 40, "b" * 40
# A child with a shortened internal wait; the parent's timeout catches a truly unbounded one.
SHORT_WAIT = ("import runpy, sys; g = runpy.run_path(sys.argv[1])['main'].__globals__; "
              "g['LOCK_WAIT'] = 0.2; sys.exit(g['main'](sys.argv[2:]))")


class LogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="kstack-log-")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        patch.start()
        self.addCleanup(patch.stop)
        self.path = self.home / ".local/state/kstack/job.jsonl"

    def popen(self, *args):
        return subprocess.Popen([sys.executable, "-B", str(SCRIPT), *args],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def log(self, *args, ok=True):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                code = kl.main(list(args))
            except SystemExit as exc:  # argparse usage errors
                code = exc.code
        self.assertEqual(code, 0 if ok else 2, str(args)[:200] + err.getvalue())
        self.stderr = err.getvalue()
        return out.getvalue()

    def refused(self, *args):
        before = self.path.read_bytes() if self.path.is_file() else None
        self.log(*args, ok=False)
        self.assertEqual(self.path.read_bytes() if self.path.is_file() else None, before, args)

    def blocked(self, *args):
        """A contended lock must end in a controlled timeout, not a hang."""
        try:
            result = subprocess.run([sys.executable, "-B", "-c", SHORT_WAIT, str(SCRIPT), *args],
                                    capture_output=True, text=True, timeout=8)
        except subprocess.TimeoutExpired:
            self.fail("unbounded lock wait: " + str(args))
        self.assertEqual(result.returncode, 2, str(args) + result.stdout + result.stderr)
        self.assertIn("timeout", result.stderr)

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
        self.log(*self.agent("owner"))
        self.log(*self.agent("helper", parent="owner"))
        self.log(*self.agent("tester", role="verifiers"))
        self.refused(*self.agent("owner"))
        self.refused(*self.agent("lead"))
        self.refused("decision", "job", "--by", "ghost", "--text", "x")
        self.refused("decision", "job", "--by", "lead", "--text", "")
        self.log("decision", "job", "--by", "helper", "--text", "split")
        self.refused("owner", "job", "--pr", "0", "--agent", "owner")
        self.log("owner", "job", "--pr", "1", "--agent", "owner")
        self.refused("owner", "job", "--pr", "1", "--agent", "owner")
        self.log("author", "job", "--pr", "1", "--agent", "helper")
        self.refused("author", "job", "--pr", "1", "--agent", "ghost")
        self.refused("approve", "job", "--by", "owner", "--pr", "1")
        self.refused("approve", "job", "--by", "lead")
        self.refused("approve", "job", "--by", "lead", "--pr", "1", "--pr", "1")
        self.log("approve", "job", "--by", "lead", "--pr", "1", "--pr", "2")
        self.refused("approve", "job", "--by", "lead", "--pr", "2", "--pr", "3")
        self.log("approve", "job", "--by", "lead", "--pr", "3")  # other PRs can follow
        self.refused(*self.proof("ghost"))
        self.refused(*self.proof())
        self.refused(*self.proof("tester", head="abc"))
        self.refused(*self.proof("tester", result="OK"))
        self.refused(*self.proof("tester", evidence=""))
        self.log(*self.proof("tester"))
        self.log(*self.proof("tester", pr=None))
        records = self.records()
        self.assertEqual([r["event"] for r in records],
                         ["start", "agent", "agent", "agent", "decision", "owner", "author",
                          "approve", "approve", "test", "test"])
        approval, local = records[7], records[-1]
        self.assertEqual(approval["prs"], [1, 2])
        self.assertIsNone(local["pr"])

    def test_log_concurrent_appends_are_complete_and_serialized(self):
        self.start()
        texts = ["note-%d-" % i + "x" * 20000 for i in range(5)]
        writers = [self.popen("decision", "job", "--by", "lead", "--text", text) for text in texts]
        try:
            for writer in writers:
                out, err = writer.communicate(timeout=30)
                self.assertEqual(writer.returncode, 0, out + err)
        finally:
            for writer in writers:
                writer.kill()
                writer.communicate()
        records = self.records()
        self.assertEqual(records[0]["event"], "start")
        self.assertEqual(sorted(r["text"] for r in records[1:]), sorted(texts))

        # Deterministic contention: a second writer arriving between replay and write must wait.
        write = kl.write

        def contended(fd, record):
            self.blocked("decision", "job", "--by", "lead", "--text", "second")
            os.lseek(fd, 0, os.SEEK_SET)  # append-only: the offset must not matter
            write(fd, record)

        with mock.patch.object(kl, "write", contended):
            self.log("decision", "job", "--by", "lead", "--text", "first")
        self.assertEqual([r["text"] for r in self.records()[6:]], ["first"])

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
        duplicate_key = line()[:-2] + b',"result":"FAIL"}\n'
        nested = b"[" * 100000 + b"\n"
        bad_times = (line(at="yesterday"), line(at=None), line(at={}))
        written = (b"not json\n", duplicate_key, nested, good.splitlines()[0] + b"\n", *bad_times)
        for tail in (b'{"event":"te', good.splitlines()[-1], b"\n", b"[]\n", b"\xff\n",
                     line(event="unknown"), line(pr=True), line(pr="1"), line(head="abc"),
                     line(testers="tester"), line(extra=1), *written):
            with self.subTest(tail=tail[:40]):
                self.path.write_bytes(good + tail)
                self.refused("show", "job")
                if tail in written:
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
        fifo = subprocess.run([sys.executable, "-B", str(SCRIPT), "show", "job"],
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(fifo.returncode, 2, fifo.stdout + fifo.stderr)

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
            self.refused("owner", "job", "--pr", "3", "--agent", "owner")
            self.assertIn(str(broken), self.stderr)
            broken.unlink()
        self.log("owner", "job", "--pr", "3", "--agent", "owner")

    def test_log_show_releases_its_lock_before_printing(self):
        self.start()
        for _ in range(3):
            self.log("decision", "job", "--by", "lead", "--text", "x" * 100000)
        stalled = self.popen("show", "job")  # nobody reads: the pipe fills
        try:
            self.assertTrue(stalled.stdout.read(1))
            writer = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "decision", "job", "--by", "lead", "--text", "y"],
                capture_output=True, text=True, timeout=8)
            self.assertEqual(writer.returncode, 0, writer.stdout + writer.stderr)
        finally:
            stalled.kill()
            stalled.communicate()

    def test_log_lock_waits_are_bounded(self):
        self.start()
        self.log(*self.agent("owner"))
        before = self.path.read_bytes()
        for held, args in ((self.path.parent, ("owner", "job", "--pr", "1", "--agent", "owner")),
                           (self.path, ("show", "job")),
                           (self.path, ("decision", "job", "--by", "lead", "--text", "x"))):
            with self.subTest(args=args):
                fd = os.open(held, os.O_RDONLY)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                    self.blocked(*args)
                finally:
                    os.close(fd)
                self.assertEqual(self.path.read_bytes(), before)
        self.assertLessEqual(getattr(kl, "LOCK_WAIT", float("inf")), 30)


if __name__ == "__main__":
    unittest.main()
