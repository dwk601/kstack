import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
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
    (root / 'pid').write_text(str(os.getpid()))
    slug = re.sub('[^A-Za-z0-9]', '-', os.getcwd())
    folder = Path(os.environ['CLAUDE_CONFIG_DIR']) / 'projects' / slug
    folder.mkdir(parents=True)
    (folder / 'x.jsonl').write_text((root / 'transcript').read_text())
    if mode == 'slow':
        (root / 'ready').touch()
        time.sleep(30)
    print('{}')
elif '-p' in args:
    if mode == 'slow':
        time.sleep(30)
    print('[]' if mode == 'odd' else json.dumps({'ok': mode != 'archived', 'error': 'archived'}))
elif mode in ('Trust', 'Upload'):
    print({'Trust': 'Trust\x1b[1Cthis\x1b[1Cfolder?', 'Upload': 'Upload\x1b[1Cthis\r\nrepository'}[mode], flush=True)
    answer = sys.stdin.readline()
    (root / 'answered').write_text(answer)
elif mode == 'slow':
    print('Creating', flush=True)
    time.sleep(30)
elif mode == 'refused':
    print('Error: not connected, invalid session_id')
    sys.exit(1)
elif mode == 'detached':
    print('Creating', flush=True)
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)
    time.sleep(30)
elif mode == 'unlinked':
    print('Created cloud session: Trust this folder?')
    sys.exit(1)
else:
    print(args[-1], flush=True)
    if mode == 'echo':
        time.sleep(0.5)
    if mode == 'title':
        print('Created cloud session: Trust this folder?', flush=True)
        time.sleep(0.5)
    print('Created cloud session: x\r\nView: https://claude.ai/code/session_01Abc?from=cli')
''' % sys.executable
# A Git transport whose server never answers; the lock is free only once this process is gone.
STALL = r'''#!%s
import fcntl, os, time
from pathlib import Path
root = Path(os.environ['FAKE_ROOT'])
lock = open(root / 'lock', 'w')
fcntl.flock(lock, fcntl.LOCK_EX)
(root / 'ready').touch()
time.sleep(30)
''' % sys.executable


def assistant(text, **extra):
    return dict({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': text}]}}, **extra)


def user(text, **extra):
    return dict({'type': 'user', 'message': {'content': text}}, **extra)


HANDOVER = user('This session is being continued from another machine. State may differ.', isMeta=True)
RESUME = user('Reply with only: ok')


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

    def env(self, mode=''):
        return dict(os.environ, PATH=str(self.root / 'bin') + os.pathsep + os.environ['PATH'],
                    FAKE_ROOT=str(self.root), FAKE_MODE=mode, TMPDIR=str(self.root / 'tmp'),
                    CLAUDE_CONFIG_DIR=str(self.root / 'config'))

    def run_cli(self, *args, code=0, mode='', stdin='Do it'):
        result = subprocess.run([sys.executable, '-B', str(CLI), *args], cwd=self.repo, env=self.env(mode),
                                input=stdin, capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, code, result)
        return json.loads(result.stdout) if result.stdout else result.stderr

    def calls(self):
        path = self.root / 'calls'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def start(self, *more, **kwargs):
        return self.run_cli('start', '--role', 'build', '--model', 'opus-x', '--effort', 'medium',
                            *more, **kwargs)

    def read(self, *entries, tail=(HANDOVER, RESUME, assistant('ok')), **kwargs):
        (self.root / 'transcript').write_text('\n'.join(json.dumps(e) for e in [*entries, *tail]))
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
        for mode in ('slow', 'detached'):
            self.assertIn('UNKNOWN', self.start('--timeout', '1', mode=mode, code=4))

    def test_start_ignores_sessions_and_prompts_quoted_in_the_brief(self):
        out = self.start(stdin='See session_01Old. Trust this folder? Upload this repository')
        self.assertEqual(out['session'], 'session_01Abc')

    def test_start_waits_out_prompts_echoed_before_the_link(self):
        brief = 'Trust this folder? Upload this  repository'
        self.assertEqual(self.start(mode='echo', stdin=brief)['session'], 'session_01Abc')
        self.assertEqual(self.start(mode='title')['session'], 'session_01Abc')

    def test_start_never_reports_a_created_session_as_refused(self):
        self.assertIn('UNKNOWN', self.start(mode='unlinked', code=4))

    def test_start_rejects_unsafe_input_before_calling(self):
        self.start('--pack-ref', 'x; id', code=1)
        self.start(stdin=' \n', code=1)
        self.assertEqual(self.calls(), [])

    def test_send(self):
        out = self.run_cli('send', 'session_01Abc', stdin='- Use option 2')
        args = self.calls()[0]['args']
        self.assertIn('- Use option 2', args[1])
        self.assertFalse(args[1].startswith('-'))
        self.assertIn(out['turn'], args[1])
        self.assertIn('archived', self.run_cli('send', 'session_01Abc', mode='archived', code=1))
        self.assertIn('UNKNOWN', self.run_cli('send', 'session_01Abc', '--timeout', '1', mode='slow', code=4))
        self.assertIn('UNKNOWN', self.run_cli('send', 'session_01Abc', mode='odd', code=4))
        self.assertIn('expected a session ID', self.run_cli('send', '--', '--help', code=1))

    def test_read_returns_status_and_message(self):
        out = self.read(assistant('Asked\n' + status(state='needs_input', question='A or B?')))
        self.assertEqual(out['status']['question'], 'A or B?')
        self.assertTrue(out['message'].startswith('Asked'))

    def test_read_reports_working_unless_the_status_is_the_last_word(self):
        done = assistant(status())
        result = {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'content': 'x'}]}}
        for entries in ([assistant(status(turn='t1'))], [assistant(status(), isSidechain=True)],
                        [user(status())], [assistant(status() + '\nstill going')],
                        [assistant(status(state='great'))], [assistant('KSTACK-STATUS {broken}')],
                        [done, user('CI failed', isMeta=True)], [done, result],
                        [done, user('CI failed'), assistant('Fixing CI now')]):
            with self.subTest(entries=entries):
                self.assertEqual(self.read(*entries, code=3), {'status': {'state': 'working'}})

    def test_read_never_trusts_its_own_resume_reply(self):
        tail = (HANDOVER, RESUME, assistant('ok\n' + status()))
        self.read(assistant('Working'), tail=tail, code=3)
        self.assertIn('unrecognized', self.read(assistant(status()), tail=(), code=1))

    def test_read_isolated_and_cleans_up(self):
        for mode, code in (('', 0), ('gone', 1)):
            with self.subTest(mode=mode):
                self.read(assistant(status()), mode=mode, code=code)
                self.assertNotEqual(self.calls()[-1]['cwd'], str(self.repo))
                self.assertEqual(self.calls()[-1]['args'][4:8], ['--tools', '', '--setting-sources', 'user'])
                self.assert_clean()

    def assert_clean(self):
        self.assertEqual(list((self.root / 'tmp').iterdir()), [])
        self.assertEqual(list(self.root.glob('config/projects/*')), [])

    def test_interrupted_read_cleans_up(self):
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            with self.subTest(signal=sig):
                (self.root / 'transcript').write_text('')
                (self.root / 'ready').unlink() if (self.root / 'ready').exists() else None
                with subprocess.Popen([sys.executable, '-B', str(CLI), 'read', 'session_01Abc', '--turn', 't2'],
                                      cwd=self.repo, env=self.env('slow'), stderr=subprocess.DEVNULL) as child:
                    deadline = time.monotonic() + 10
                    while not (self.root / 'ready').exists():
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(0.01)
                    child.send_signal(sig)
                    self.assertEqual(child.wait(timeout=10), 128 + sig)
                self.assert_clean()
                with self.assertRaises(ProcessLookupError):
                    os.kill(int((self.root / 'pid').read_text()), 0)

    def test_stalled_clone_leaves_no_process(self):
        helper = self.root / 'bin/git-remote-stall'
        helper.write_text(STALL)
        helper.chmod(0o755)
        subprocess.run(['git', 'remote', 'set-url', 'origin', 'stall::s3cret'], cwd=self.repo, check=True)
        ready = self.root / 'ready'
        for sig in (None, signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            with self.subTest(signal=sig):
                if ready.exists():
                    ready.unlink()
                with subprocess.Popen([sys.executable, '-B', str(CLI), 'read', 'session_01Abc', '--turn', 't2',
                                       '--timeout', '20' if sig else '2'], cwd=self.repo, env=self.env(),
                                      stderr=subprocess.PIPE, text=True) as child:
                    deadline = time.monotonic() + 10
                    while not ready.exists():
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(0.01)
                    if sig:
                        child.send_signal(sig)
                    self.assertEqual(child.wait(timeout=10), 128 + sig if sig else 1)
                    self.assertNotIn('s3cret', child.stderr.read() if not sig else '')
                self.assert_clean()
                self.assert_unlocked()

    def assert_unlocked(self):
        deadline = time.monotonic() + 5
        with open(self.root / 'lock') as lock:
            while True:
                try:
                    return fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    self.assertLess(time.monotonic(), deadline, 'a child of the clone is still running')
                    time.sleep(0.05)

    def test_clone_failure_hides_the_url(self):
        subprocess.run(['git', 'remote', 'set-url', 'origin', '/missing/s3cret'], cwd=self.repo, check=True)
        self.assertNotIn('s3cret', self.read(code=1))


if __name__ == '__main__':
    unittest.main()
