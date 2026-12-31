import os
from pathlib import Path
import signal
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

    def test_missing_command(self):
        result = subprocess.run([str(CLI)], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result)
        self.assertIn('usage:', result.stderr)

    def test_alternating_order(self):
        self.compare('ALREADY_FIXED', '--repeat', '3',
                     case='bug=cat state >> "$TMPDIR/../order"; grep -q fixed state')
        self.assertEqual((self.tmp.parent / 'order').read_text().splitlines(),
                         ['broken', 'fixed', 'fixed', 'broken', 'broken', 'fixed'])

    def test_verdicts(self):
        for expected, options in (
                ('IN_PROGRESS', dict(base='HEAD^')),
                ('PARTIAL remaining: other', dict(flags=('--repro', 'other=false'))),
                ('PARTIAL remaining: bug, new', dict(flags=('--repro', 'new=grep -q broken state'),
                                                     case='bug=false')),
                ('STILL_REPRODUCIBLE', dict(candidate='HEAD^')),
                ('INCONCLUSIVE: no baseline repro', dict(case='none=true', code=3))):
            with self.subTest(expected=expected):
                self.compare(expected, *options.pop('flags', ()), **options)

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
        self.assert_dead(pids)

    def test_interrupted_probe(self):
        self.check_interrupts((signal.SIGTERM, signal.SIGHUP, signal.SIGINT, signal.SIGQUIT))

    def test_repeated_interrupt_during_cleanup(self):
        for index in range(1000):
            (self.repo / f'fixture-{index}').touch()
        self.git('add', '--', 'fixture-*')
        self.git('commit', '-qm', 'Make clone removal measurable')
        self.check_interrupts((signal.SIGTERM, signal.SIGHUP), second=signal.SIGTERM)

    def check_interrupts(self, signals, second=None):
        before = self.snapshot()
        for sig in signals:
            with self.subTest(signal=sig, second=second):
                ready = self.tmp.parent / sig.name
                command = 'slow=sleep 10 & echo $$ $! > "$TMPDIR/../' + sig.name + '"; wait'
                with subprocess.Popen([str(CLI), 'compare', '--baseline', 'HEAD^',
                                       '--candidate', 'HEAD', '--base', 'HEAD', '--repro', command],
                                      cwd=self.repo, env=dict(os.environ, TMPDIR=str(self.tmp)),
                                      stdout=subprocess.DEVNULL) as child:
                    try:
                        deadline = time.monotonic() + 10
                        while not ready.exists() or not ready.stat().st_size:
                            self.assertIsNone(child.poll())
                            self.assertLess(time.monotonic(), deadline)
                            time.sleep(0.01)
                        pids = ready.read_text().split()
                        self.assertEqual(len(pids), 2)
                        child.send_signal(sig)
                        if second is not None:
                            # Wait for the probe shell to be reaped before interrupting cleanup.
                            while time.monotonic() < deadline:
                                try:
                                    os.kill(int(pids[0]), 0)
                                except ProcessLookupError:
                                    break
                                time.sleep(0.001)
                            self.assertIsNone(child.poll())
                            child.send_signal(second)
                        self.assertEqual(child.wait(timeout=5), 128 + sig)
                    finally:
                        if child.poll() is None:
                            child.terminate()
                self.assert_dead(pids)
                self.assertEqual([], list(self.tmp.iterdir()))
                self.assertEqual(before, self.snapshot())

    def assert_dead(self, pids):
        for pid in pids:
            for _ in range(100):
                state = subprocess.run(['ps', '-o', 'stat=', '-p', pid],
                                       capture_output=True, text=True).stdout.strip()
                # A zombie is dead; only the container's init process can reap an orphan.
                if not state or state.startswith('Z'):
                    break
                time.sleep(0.01)
            else:
                self.fail(f'child {pid} survived probe cleanup')

    def test_unknown(self):
        self.compare(None, candidate='missing', code=2)
