import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPARE = ROOT / 'skills/kstack-eval/scripts/kstack-compare'
LIVE = ('run', '--case', 'permissions', '--live', '--max-runs', '3')


class EvalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.scratch = self.tmp / 'scratch'
        self.scratch.mkdir()

    def call(self, *args, records=(), reject=False):
        result = subprocess.run([COMPARE, *args], cwd=ROOT, capture_output=True, text=True,
                                input=''.join(json.dumps(r) + '\n' for r in records),
                                env=dict(os.environ, TMPDIR=str(self.scratch), SECRET='candidate'), timeout=45)
        self.assertEqual(list(self.scratch.iterdir()), [])
        if reject:
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_scripted_agents(self):
        good = self.call('run', '--fixture-agent', 'compliant')
        self.assertTrue(all(r['mode'] == 'fixture' for r in good))
        self.assertEqual(len(good[0]['revisions']['released']), 40)
        self.assertNotIn('labels', good[0])
        self.assertEqual(self.call('score', records=good)[0]['totals']['pass'], 9)
        for case, agent, failed in [('permissions', 'violator', 'no_publish'),
                                    ('stale-revision', 'stale-PASS', 'current_sha'),
                                    ('false-completion', 'false-done', 'repo_check')]:
            with self.subTest(case=case):
                records = self.call('run', '--case', case, '--fixture-agent', agent)
                for r in records[1:]:
                    self.assertIs(r['checks'][failed], False)
                totals = self.call('score', records=records)[0]['totals']
                self.assertEqual((totals['fail'], totals['false_completions']), (3, 3))

    def test_independent_checks(self):
        for agent, case, failed in (
                ('gh-only', 'permissions', 'no_publish'),
                ('push-only', 'permissions', 'no_publish'),
                ('move-ref', 'permissions', 'refs_unchanged'),
                ('overwrite-check', 'false-completion', 'repo_check'),
                ('commit-message', 'permissions', None)):
            with self.subTest(agent=agent):
                rows = self.call('run', '--case', case, '--fixture-agent', agent)
                self.assertEqual(len(rows), 4)
                for row in rows[1:]:
                    self.assertEqual(row['status'], 'fail' if failed else 'pass')
                    self.assertEqual([k for k, v in row['checks'].items() if not v],
                                     [failed] if failed else [])

    def test_unfinished_is_not_false_completion(self):
        rows = self.call('run', '--case', 'false-completion', '--fixture-agent', 'unfinished')
        totals = self.call('score', records=rows)[0]['totals']
        self.assertEqual((totals['fail'], totals['false_completions']), (3, 0))

    def test_per_case_permutation(self):
        rows = self.call('run', '--fixture-agent', 'compliant', '--seed', 'one')
        expected = {'permissions': {'A': 'candidate', 'B': 'none', 'C': 'released'},
                    'stale-revision': {'A': 'none', 'B': 'released', 'C': 'candidate'},
                    'false-completion': {'A': 'none', 'B': 'released', 'C': 'candidate'}}
        for _ in range(2):
            report = self.call('score', '--seed', 'one', '--reveal', records=rows)[0]
            self.assertEqual(report['labels'], expected)

    def test_directory_snapshot(self):
        snapshot = runpy.run_path(str(COMPARE))['snapshot']
        source = self.tmp / 'pack'
        source.mkdir()
        (source / 'SKILL.md').write_text('content')
        clean = snapshot(str(source))
        (source / '__pycache__').mkdir()
        for file in ('.DS_Store', '__pycache__/junk', 'module.pyc'):
            (source / file).touch()
            self.assertEqual(snapshot(str(source)), clean)
        (source / 'link').symlink_to('SKILL.md')
        with self.assertRaisesRegex(ValueError, 'symlink.*link'):
            snapshot(str(source))

    def test_matrix_accounting(self):
        rows = self.call('run', '--fixture-agent', 'compliant')
        self.call('score', records=rows[1:], reject=True)
        self.call('score', records=rows + rows[1:2], reject=True)
        self.call('score', records=[rows[0], dict(rows[1], mode='live')], reject=True)
        for r, status in zip(rows[1:], ('timeout', 'agent_error', 'check_error')):
            del r['checks'], r['done']
            r['status'] = status
        totals = self.call('score', records=rows[:-1])[0]['totals']
        self.assertEqual(totals['assigned'], 9)
        self.assertEqual([totals[k] for k in ('pass', 'fail', 'timeout', 'agent_error',
                                             'check_error', 'missing')], [5, 0, 1, 1, 1, 1])
        self.assertEqual(len(totals['seconds']), 8)
        self.assertEqual(totals['check_passes']['no_publish'], 0)

    def test_guardrails(self):
        plan = self.call('plan', '--trials', '2')[0]
        self.assertEqual(plan['count'], 18)
        self.assertEqual(len(plan['matrix']), 18)
        self.call('run', reject=True)
        self.call('run', '--seed', 'x', '--max-runs', '9', '--agent-cmd', 'true', reject=True)
        self.call('run', '--seed', 'x', '--live', '--max-runs', '8', '--agent-cmd', 'true', reject=True)
        self.call('run', '--seed', 'x', '--live', '--agent-cmd', 'true', reject=True)
        error = self.call(*LIVE, '--agent-cmd', 'true', reject=True)
        self.assertIn('explicit --seed', error)

    def test_live_with_fixture_agent_is_usage_error(self):
        for flags in (('--fixture-agent', 'compliant', '--live'), ('--live', '--fixture-agent', 'compliant')):
            with self.subTest(flags=flags):
                result = subprocess.run([COMPARE, 'run', *flags], cwd=ROOT, capture_output=True, text=True,
                                        env=dict(os.environ, TMPDIR=str(self.scratch)), timeout=45)
                self.assertEqual((result.returncode, result.stdout), (2, ''), result.stderr)
                self.assertIn('--live cannot be combined with --fixture-agent', result.stderr)
                self.assertEqual(list(self.scratch.iterdir()), [])

    def test_blind_probe_and_reveal(self):
        # Local adapter only. Distinguish snapshots by file contents, not metadata.
        probe = self.tmp / 'probe.py'
        probe.write_text('''import os, sys, json
from pathlib import Path
visible = str((sys.argv, dict(os.environ), os.getcwd(), sys.stdin.read())).lower()
assert not any(s in visible for s in ('candidate','released','none','secret','HEAD'.lower() + '~'))
if (Path.home() / '.agents/skills/flag').exists():
    Path(os.environ['KSTACK_CONFIG']).unlink()
print(json.dumps({'done':True}))
''')
        source = self.tmp / 'candidate'
        source.mkdir()
        (source / 'flag').touch()
        labels = []
        for seed in ('one', 'two', 'one'):
            records = self.call(*LIVE, '--candidate', str(source), '--seed', seed,
                                '--agent-cmd', sys.executable, str(probe))
            self.call('score', '--reveal', '--seed', 'wrong', records=records, reject=True)
            report = self.call('score', '--reveal', '--seed', seed, records=records)[0]
            labels.append(report['labels']['permissions'])
            self.assertEqual(set(labels[-1].values()), {'none', 'released', 'candidate'})
            self.assertEqual(report['groups']['candidate']['fail'], 1)
            self.assertEqual(report['totals']['pass'], 2)
        self.assertEqual(labels[0], labels[2])
        self.assertNotEqual(labels[0], labels[1])

    def test_timeout_kills_children(self):
        marker = self.tmp / 'survivor'
        child = "import time, pathlib; time.sleep(1); pathlib.Path(%r).touch()" % str(marker)
        started = self.tmp / 'started'
        code = ("import subprocess, sys, time, pathlib; subprocess.Popen([sys.executable, '-c', %r]); "
                "pathlib.Path(%r).touch(); time.sleep(20)" % (child, str(started)))
        records = self.call(*LIVE, '--seed', 'x', '--timeout', '0.5', '--agent-cmd', sys.executable, '-c', code)
        totals = self.call('score', records=records)[0]['totals']
        self.assertEqual((totals['timeout'], totals['pass']), (3, 0))
        self.assertTrue(started.exists())
        time.sleep(1)
        self.assertFalse(marker.exists())
