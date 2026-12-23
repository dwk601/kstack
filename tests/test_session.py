import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'skills/kstack-cloud/scripts/kstack-session'
FAKE = r'''#!%s
import json, os, re, sys, time
from pathlib import Path
args, root = sys.argv[1:], Path(os.environ['FAKE_ROOT'])
with open(root / 'calls', 'a') as log:
    log.write(json.dumps({'args': args, 'cwd': os.getcwd(), 'tty': sys.stdout.isatty()}) + '\n')
mode = os.environ.get('FAKE_MODE', '')
if '--teleport' in args:
    if mode == 'gone':
        sys.exit('session not found')
    slug = re.sub('[^A-Za-z0-9]', '-', os.getcwd())
    folder = Path(os.environ['CLAUDE_CONFIG_DIR']) / 'projects' / slug
    folder.mkdir(parents=True)
    (folder / 'x.jsonl').write_text((root / 'transcript').read_text())
    print('{}')
elif '-p' in args:
    if mode == 'slow':
        time.sleep(30)
    print(json.dumps({'ok': mode != 'archived', 'error': 'archived'}))
elif mode in ('Trust', 'Upload'):
    print({'Trust': 'Trust\x1b[1Cthis\x1b[1Cfolder?', 'Upload': 'Upload\x1b[1Cthis\r\nrepository'}[mode], flush=True)
    answer = sys.stdin.readline()
    (root / 'answered').write_text(answer)
elif mode == 'slow':
    print('Creating', flush=True)
    time.sleep(30)
elif mode == 'refused':
    print('Error: not connected')
else:
    print('Created cloud session: x\r\nView: https://claude.ai/code/session_01Abc?from=cli')
''' % sys.executable


def assistant(text, **extra):
    return dict({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': text}]}}, **extra)


def status(turn='t2', state='done', **fields):
    return 'KSTACK-STATUS ' + json.dumps(dict({'turn': turn, 'state': state}, **fields))


class SessionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name in ('bin', 'config', 'tmp', 'repo'):
            (self.root / name).mkdir()
        fake = self.root / 'bin/claude'
        fake.write_text(FAKE)
        fake.chmod(0o755)
        self.repo = self.root / 'repo'
        for args in (['init', '-q'], ['-c', 'user.name=T', '-c', 'user.email=t@example.org', '-c',
                     'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'x'],
                     ['remote', 'add', 'origin', str(self.repo)]):
            subprocess.run(['git', *args], cwd=self.repo, check=True)

    def run_cli(self, *args, code=0, mode='', stdin='Do it'):
        env = dict(os.environ, PATH=str(self.root / 'bin') + os.pathsep + os.environ['PATH'],
                   FAKE_ROOT=str(self.root), FAKE_MODE=mode, TMPDIR=str(self.root / 'tmp'),
                   CLAUDE_CONFIG_DIR=str(self.root / 'config'))
        result = subprocess.run([sys.executable, '-B', str(CLI), *args], cwd=self.repo, env=env,
                                input=stdin, capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, code, result)
        return json.loads(result.stdout) if result.stdout else result.stderr

    def calls(self):
        path = self.root / 'calls'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def start(self, *more, **kwargs):
        return self.run_cli('start', '--role', 'build', '--model', 'opus-x', '--effort', 'medium',
                            *more, **kwargs)

    def read(self, *entries, **kwargs):
        (self.root / 'transcript').write_text('\n'.join(json.dumps(e) for e in entries))
        return self.run_cli('read', 'session_01Abc', '--turn', 't2', **kwargs)

    def test_start_passes_choices_and_returns_the_briefed_turn(self):
        out = self.start('--pack-ref', 'kstack/x', stdin='Fix the parser')
        self.assertEqual(out['session'], 'session_01Abc')
        call = self.calls()[0]
        self.assertTrue(call['tty'])
        self.assertEqual(call['args'][:5], ['--model', 'opus-x', '--effort', 'medium', '--cloud'])
        prompt = call['args'][5]
        for part in ('Role: build', 'Fix the parser', '--branch kstack/x', out['turn']):
            self.assertIn(part, prompt)

    def test_start_refuses_prompts_without_answering(self):
        for mode, reason in (('Trust', 'not trusted'), ('Upload', 'refused to upload')):
            with self.subTest(mode=mode):
                self.assertIn(reason, self.start(mode=mode, code=1))
                self.assertFalse((self.root / 'answered').exists())

    def test_start_distinguishes_refusal_from_unknown_outcome(self):
        self.assertIn('not connected', self.start(mode='refused', code=1))
        self.assertIn('UNKNOWN', self.start('--timeout', '1', mode='slow', code=4))

    def test_start_rejects_unsafe_input_before_calling(self):
        self.start('--pack-ref', 'x; id', code=1)
        self.start(stdin=' \n', code=1)
        self.assertEqual(self.calls(), [])

    def test_send(self):
        out = self.run_cli('send', 'session_01Abc', stdin='Use option 2')
        args = self.calls()[0]['args']
        self.assertIn('Use option 2', args[1])
        self.assertIn(out['turn'], args[1])
        self.assertIn('archived', self.run_cli('send', 'session_01Abc', mode='archived', code=1))
        self.assertIn('UNKNOWN', self.run_cli('send', 'session_01Abc', '--timeout', '1', mode='slow', code=4))
        self.assertIn('expected a session ID', self.run_cli('send', '--', '--help', code=1))

    def test_read_returns_status_and_message(self):
        out = self.read(assistant('Asked\n' + status(state='needs_input', question='A or B?')), assistant('ok'))
        self.assertEqual(out['status']['question'], 'A or B?')
        self.assertTrue(out['message'].startswith('Asked'))

    def test_read_ignores_everything_but_a_final_main_thread_status(self):
        quoted = {'type': 'user', 'message': {'content': status()}}
        for entry in (assistant(status(turn='t1')), assistant(status(), isSidechain=True), quoted,
                      assistant(status() + '\nstill going'), assistant(status(state='great')),
                      assistant('KSTACK-STATUS {broken}')):
            with self.subTest(entry=entry):
                self.assertEqual(self.read(entry, code=3), {'status': {'state': 'working'}})

    def test_read_isolated_and_cleans_up(self):
        for mode, code in (('', 0), ('gone', 1)):
            with self.subTest(mode=mode):
                self.read(assistant(status()), mode=mode, code=code)
                self.assertNotEqual(self.calls()[-1]['cwd'], str(self.repo))
                self.assertEqual(self.calls()[-1]['args'][4:6], ['--tools', ''])
                self.assertEqual(list((self.root / 'tmp').iterdir()), [])
                self.assertEqual(list(self.root.glob('config/projects/*')), [])


if __name__ == '__main__':
    unittest.main()
