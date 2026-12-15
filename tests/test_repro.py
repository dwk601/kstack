import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest


CLI = Path(__file__).resolve().parents[1] / 'skills/kstack-debug/scripts/kstack-repro'


class ReproTests(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.repo, text=True).strip()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.repo = root / 'repo'
        self.tmp = root / 'tmp'
        self.repo.mkdir()
        self.tmp.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.org')
        self.git('config', 'commit.gpgsign', 'false')
        self.file = self.repo / 'state'
        for state in ('broken', 'fixed'):
            self.file.write_text(state + '\n')
            self.git('add', 'state')
            self.git('commit', '-qm', state)
        self.file.write_text('dirty')
        self.extra = self.repo / 'extra'
        self.extra.write_text('untracked')

    def snapshot(self):
        return (self.git('rev-parse', 'HEAD'), self.git('show-ref'),
                self.git('worktree', 'list', '--porcelain'), self.git('status', '--porcelain'),
                self.file.read_bytes(), self.extra.read_bytes())

    def compare(self, verdict, *more, candidate='HEAD', base='HEAD',
                case='bug=grep -q fixed state', code=0):
        before = self.snapshot()
        result = subprocess.run([str(CLI), 'compare', '--baseline', 'HEAD^',
                                 '--candidate', candidate, '--base', base, '--repro', case, *more],
                                env=dict(os.environ, TMPDIR=str(self.tmp)), cwd=self.repo,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(before, self.snapshot())
        self.assertEqual([], list(self.tmp.iterdir()))
        self.assertEqual(result.returncode, code, result)
        if verdict:
            self.assertTrue(result.stdout.splitlines()[-1].startswith(verdict), result)
        return result.stdout

    def test_fixed(self):
        self.compare('ALREADY_FIXED')

    def test_open(self):
        self.compare('IN_PROGRESS', base='HEAD^')

    def test_partial(self):
        self.compare('PARTIAL remaining: other', '--repro', 'other=false')

    def test_regression_without_improvement(self):
        self.compare('PARTIAL remaining: bug, new', '--repro', 'new=grep -q broken state',
                     case='bug=false')

    def test_still(self):
        self.compare('STILL_REPRODUCIBLE', candidate='HEAD^')

    def test_no_baseline(self):
        self.compare('INCONCLUSIVE: no baseline repro', case='none=true', code=3)

    def test_flaky(self):
        out = self.compare('INCONCLUSIVE', '--repro', 'flip=test -f seen || { touch seen; exit 1; }', code=3)
        self.assertIn('flaky', out)

    def test_untestable(self):
        out = self.compare('INCONCLUSIVE', '--repro', 'setup=exit 2', code=3)
        self.assertIn('untestable', out)
        self.assertIn('exit 2', out)

    def test_timeout(self):
        out = self.compare('INCONCLUSIVE', '--timeout', '0.2', '--repro',
                           'slow=sleep 30 & echo $! >> "$TMPDIR/../pids"; wait', code=3)
        self.assertIn('timeout', out)
        pids = (self.tmp.parent / 'pids').read_text().splitlines()
        self.assertEqual(len(pids), 4)
        for pid in pids:
            for _ in range(100):
                try:
                    os.kill(int(pid), 0)
                except ProcessLookupError:
                    break
                time.sleep(0.01)
            else:
                self.fail(f'child {pid} survived timeout')

    def test_unknown(self):
        self.compare(None, candidate='missing', code=2)
