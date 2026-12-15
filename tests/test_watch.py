import itertools
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unittest
from argparse import Namespace
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/kstack-finish/scripts/kstack-watch'
w = SimpleNamespace(**runpy.run_path(str(SCRIPT)))
HEAD, TIP = 'a' * 40, 'b' * 40
ARGS = Namespace(command='status', deadline=None, timeout_seconds=None, expect_head=HEAD,
                 expect_base_ref='main', expect_base_sha=TIP, expect_check=[])
GOOD = dict(__typename='CheckRun', name='build', status='COMPLETED', conclusion='SUCCESS')
BAD = dict(__typename='StatusContext', context='lint', state='FAILURE')
BASE = dict(state='OPEN', isDraft=False, headRefOid=HEAD, baseRefName='main',
            baseRef={'target': {'oid': TIP}}, mergeable='MERGEABLE', mergeStateStatus='CLEAN',
            reviewDecision=None, mergeQueueEntry=None)
FACTS = dict(BASE, complete=True, checks=[GOOD], threads=[], reviews=[])


def connection(nodes, more=False):
    return dict(nodes=nodes, pageInfo=dict(hasNextPage=more, endCursor='next' if more else None))


def page(checks=None, threads=None, reviews=None, **fields):
    commit = dict(oid=fields.get('headRefOid', HEAD),
                  statusCheckRollup=dict(contexts=checks or connection([GOOD])))
    pr = dict(BASE, commits=dict(nodes=[dict(commit=commit)]), reviewThreads=threads or connection([]),
              latestOpinionatedReviews=reviews or connection([]))
    pr.update(fields)
    return dict(data=dict(repository=dict(pullRequest=pr)))


class Decisions(unittest.TestCase):
    def test_ready_product(self):
        domains = dict(state=['OPEN', 'CLOSED', 'MERGED'], isDraft=[True, False],
                       headRefOid=[HEAD, TIP], baseRefName=['main', 'dev'],
                       baseRef=[BASE['baseRef'], {'target': {'oid': HEAD}}],
                       mergeable=['MERGEABLE', 'UNKNOWN', 'CONFLICTING'],
                       mergeStateStatus='CLEAN HAS_HOOKS DRAFT UNKNOWN DIRTY BLOCKED UNSTABLE BEHIND'.split(),
                       reviewDecision=[None, 'APPROVED', 'CHANGES_REQUESTED', 'REVIEW_REQUIRED'],
                       mergeQueueEntry=[None, {'id': 'q'}], threads=[[], [{'isResolved': False}]],
                       reviews=[[], [{'state': 'CHANGES_REQUESTED'}]],
                       checks=[[], [GOOD], [BAD], [dict(BAD, state='PENDING')]])
        for values in itertools.product(*domains.values()):
            facts = dict(zip(domains, values), complete=True)
            allowed = all(v == FACTS[k] or (k == 'mergeStateStatus' and v == 'HAS_HOOKS') or
                          (k == 'reviewDecision' and v == 'APPROVED') for k, v in facts.items())
            self.assertEqual(w.decide(facts, ARGS)['decision'] == 'READY', allowed, facts)

    def test_checks_and_reasons(self):
        for result in 'SUCCESS SKIPPED NEUTRAL FAILURE CANCELLED TIMED_OUT ACTION_REQUIRED STALE STARTUP_FAILURE'.split():
            facts = dict(FACTS, checks=[dict(GOOD, conclusion=result)])
            expected = 'READY' if result in ('SUCCESS', 'SKIPPED', 'NEUTRAL') else 'FAILING'
            self.assertEqual(w.decide(facts, ARGS)['decision'], expected)
        args = Namespace(**vars(ARGS))
        args.expect_check = ['deploy']
        facts = dict(FACTS, checks=[BAD], mergeable='CONFLICTING', isDraft=True,
                     threads=[dict(isResolved=False)], reviewDecision='CHANGES_REQUESTED')
        self.assertEqual(w.decide(facts, args)['reasons'], dict(ci_failed=['lint'], ci_missing=['deploy'],
                         conflict=True, draft=True, unresolved_threads=1, changes_requested=True))
        self.assertEqual(w.decide(dict(facts, headRefOid=TIP), args)['decision'], 'CHANGED')
        for state in ('CLOSED', 'MERGED'):
            result = w.decide(dict(facts, state=state, headRefOid=TIP), args)
            self.assertEqual(result['decision'], state)
            self.assertFalse(result['head_matches'])
        pending = dict(FACTS, checks=[dict(BAD, state='EXPECTED')], reviewDecision='REVIEW_REQUIRED',
                       mergeQueueEntry=dict(id='q'), mergeable='UNKNOWN')
        self.assertEqual(w.decide(pending, ARGS)['reasons'], dict(ci_pending=['lint'],
                         review_required=True, queued=True, mergeability_unknown=True))

    def test_decision_order(self):
        for fields, expected in [
                (dict(checks=[BAD], reviewDecision='REVIEW_REQUIRED'), 'FAILING'),
                (dict(checks=[], reviewDecision='REVIEW_REQUIRED'), 'PENDING'),
                (dict(checks=[], headRefOid=TIP), 'CHANGED'),
                (dict(checks=[], isDraft=True), 'FAILING')]:
            with self.subTest(fields=fields):
                self.assertEqual(w.decide(dict(FACTS, **fields), ARGS)['decision'], expected)
        behind = w.decide(dict(FACTS, mergeStateStatus='BEHIND'), ARGS)
        self.assertEqual(behind['decision'], 'CHANGED')
        self.assertEqual(behind['reasons'], {'base_behind': True})
        for status in ('BLOCKED', 'UNSTABLE'):
            self.assertEqual(w.decide(dict(FACTS, mergeStateStatus=status), ARGS),
                             dict(decision='UNKNOWN', reason='unexplained_' + status.lower()))
        merged = w.decide(dict(FACTS, state='MERGED'), ARGS)
        self.assertEqual(merged['decision'], 'MERGED')
        self.assertIs(merged['head_matches'], True)

    def test_incomplete_snapshot(self):
        for value in (None, 0, 1, 'false'):
            with self.subTest(value=value):
                checks = connection([GOOD], True)
                checks['pageInfo']['hasNextPage'] = value
                pages = iter([page(checks=checks), page()])
                self.assertEqual(w.watch(ARGS, read=lambda *_: next(pages))['decision'], 'UNKNOWN')
                facts = dict(FACTS, threads=[dict(isResolved=value)])
                self.assertEqual(w.decide(facts, ARGS)['decision'], 'UNKNOWN')
        stale = page()
        stale['data']['repository']['pullRequest']['commits']['nodes'][0]['commit']['oid'] = TIP
        self.assertEqual(w.watch(ARGS, read=lambda *_: stale)['decision'], 'UNKNOWN')

    def test_status_read_timeout(self):
        now = 0
        def fetch(args, cursors, timeout):
            nonlocal now
            self.assertEqual(now, 0, 'another page requested after deadline')
            now += 61
            return page(checks=connection([GOOD], True))

        result = w.watch(ARGS, clock=lambda: now, read=fetch)
        self.assertEqual(result, dict(decision='UNKNOWN', reason='read_timeout'))

    def test_consecutive_failures(self):
        args = Namespace(**vars(ARGS))
        args.command, args.deadline = 'wait', 1000
        for tail, expected in [([None, None, page()], 'READY'), ([None] * 3, 'UNKNOWN')]:
            with self.subTest(expected=expected):
                responses = [None, page(mergeable='UNKNOWN')] + tail
                def fetch(*_):
                    response = responses.pop(0)
                    if response is None:
                        raise OSError
                    return response

                result = w.watch(args, lambda: 0, lambda _: None, fetch)
                self.assertEqual(result['decision'], expected)
                self.assertFalse(responses)
                if expected == 'UNKNOWN':
                    self.assertEqual(result['reason'], 'api_failure')

    def test_invalid(self):
        for key in FACTS:
            partial = FACTS.copy()
            del partial[key]
            for f in (partial, dict(FACTS, **{key: [] if key not in ('checks', 'threads', 'reviews') else {}})):
                self.assertEqual(w.decide(f, ARGS)['decision'], 'UNKNOWN', f)
        for f in (None, [], dict(FACTS, complete=False), dict(FACTS, reviews=[dict(state='NEW')]),
                  dict(FACTS, mergeStateStatus='BLOCKED'), dict(FACTS, mergeStateStatus='UNSTABLE'),
                  dict(FACTS, checks=[dict(GOOD, conclusion='NEW')]), dict(FACTS, checks=[None]),
                  dict(FACTS, checks=[dict(BAD, state='NEW')]), dict(FACTS, threads=[{}])):
            self.assertEqual(w.decide(f, ARGS)['decision'], 'UNKNOWN')

    def test_reads(self):
        def read(*pages):
            iterator = iter(pages)
            return w.watch(ARGS, read=lambda *_: next(iterator))['decision']
        bad = connection([GOOD], True)
        bad['pageInfo']['endCursor'] = None
        for response in (dict(page(), errors=[{}]), {}, page(checks=bad), page(state='NEW')):
            self.assertEqual(read(response), 'UNKNOWN')
        first = page(checks=connection([GOOD], True))
        moved = page(headRefOid=TIP)
        self.assertEqual(read(first, moved, moved), 'CHANGED')
        self.assertEqual(read(first, page(threads=connection([dict(isResolved=False)]))), 'UNKNOWN')
        for drift in (dict(reviewDecision='CHANGES_REQUESTED'), dict(mergeStateStatus='DIRTY')):
            self.assertEqual(read(page(checks=connection([GOOD], True), **drift), page()), 'UNKNOWN')
            self.assertEqual(read(first, page(**drift)), 'UNKNOWN')
        self.assertEqual(read(*([first, moved] * 3)), 'UNKNOWN')
        pages = []
        for i in range(100):
            conn = connection([GOOD], True)
            conn['pageInfo']['endCursor'] = str(i)
            pages.append(page(checks=conn))
        self.assertEqual(read(*pages), 'UNKNOWN')

    def test_deadline(self):
        for duration in (1, 5, 60, 200):
            now = 0
            def sleep(seconds):
                nonlocal now
                self.assertLessEqual(seconds, duration - now)
                now += seconds

            def fetch(args, cursors, timeout):
                self.assertGreater(timeout, 0)
                self.assertLessEqual(timeout, duration - now)
                sleep(min(timeout, 0.25))
                return page(mergeable='UNKNOWN')

            args = Namespace(**vars(ARGS))
            args.command, args.deadline = 'wait', duration
            result = w.watch(args, lambda: now, sleep, fetch)
            self.assertEqual(now, duration)
            self.assertEqual(result['decision'], 'TIMEOUT')
            self.assertEqual(result['last']['decision'], 'PENDING')
        calls = []
        def broken(*values):
            calls.append(values)
            raise OSError
        self.assertEqual(w.watch(args, lambda: 0, lambda _: None, broken)['reason'], 'api_failure')
        self.assertEqual(len(calls), 3)


class CLI(unittest.TestCase):
    pins = ('--pr', '1', '--repo', 'o/r', '--expect-head', HEAD)

    def run_fake(self, command, expected, *responses, flags=(), pins=pins):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / 'gh'
            fake.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
record = Path(__file__).with_name('calls')
calls = json.loads(record.read_text()) if record.exists() else []
calls.append(sys.argv[1:])
record.write_text(json.dumps(calls))
print(json.dumps(json.loads(os.environ['PAGES'])[len(calls)-1]))
''')
            fake.chmod(0o755)
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ['PATH'], PAGES=json.dumps(responses))
            result = subprocess.run([SCRIPT, command, *pins, *flags], capture_output=True,
                                    text=True, env=env, timeout=10)
            self.assertEqual(result.returncode, expected, result)
            if expected == 2:
                self.assertFalse((Path(tmp) / 'calls').exists())
                return
            calls = json.loads((Path(tmp) / 'calls').read_text())
            self.assertEqual(len(calls), len(responses))
            for index, argv in enumerate(calls):
                if index:
                    self.assertTrue(any(v.endswith('=next') for v in argv))
                self.assertEqual(argv[:2], ['api', 'graphql'])
                self.assertNotIn('mutation', ' '.join(argv).lower())
                self.assertTrue(any(v.startswith('query=query ') for v in argv))
            if command == 'explain':
                return result.stdout.split(':')[0]
            self.assertEqual(len(result.stdout.splitlines()), 1)
            return json.loads(result.stdout)['decision']

    def test_required_pins(self):
        for i in range(0, len(self.pins), 2):
            with self.subTest(missing=self.pins[i]):
                self.run_fake('status', 2, pins=self.pins[:i] + self.pins[i + 2:])

    def test_bad_pins(self):
        for repo in ('owner', '/repo', 'owner/', 'a/b/c', 'a/b!', 'a b/c'):
            with self.subTest(repo=repo):
                self.run_fake('status', 2, flags=['--repo', repo])
        self.run_fake('status', 2, flags=['--expect-head', HEAD[:7]])

    def test_budget_usage(self):
        self.run_fake('wait', 2, flags=['--deadline', '1', '--timeout-seconds', '10'])
        for flag in ('--deadline', '--timeout-seconds'):
            for value in ('nan', 'inf', '0', '-1'):
                with self.subTest(flag=flag, value=value):
                    self.run_fake('wait', 2, flags=[flag, value])
            for command in ('status', 'explain'):
                with self.subTest(flag=flag, command=command):
                    self.run_fake(command, 2, flags=[flag, '10'])

    def test_pages(self):
        for name, good, bad in [('checks', GOOD, BAD), ('threads', dict(isResolved=True), dict(isResolved=False)),
                                ('reviews', dict(state='APPROVED'), dict(state='CHANGES_REQUESTED'))]:
            first = page(**{name: connection([good], True)})
            second = page(**{name: connection([bad])})
            self.assertEqual(self.run_fake('status', 4, first, second), 'FAILING')

    def test_commands(self):
        self.run_fake('wait', 2)
        self.assertEqual(self.run_fake('wait', 0, page(), flags=['--timeout-seconds', '10']), 'READY')
        self.assertEqual(self.run_fake('explain', 6, page(checks=connection([]))), 'NO_CI')
        self.assertEqual(self.run_fake('status', 1, {}), 'UNKNOWN')
        for code, decision, fields in [(3, 'PENDING', dict(mergeable='UNKNOWN')),
                                       (5, 'CHANGED', dict(headRefOid=TIP)), (7, 'MERGED', dict(state='MERGED'))]:
            self.assertEqual(self.run_fake('status', code, page(**fields)), decision)

    def test_docs(self):
        commands = {cmd for path in ROOT.rglob('*.md') for cmd in
                    re.findall(r'\bkstack-watch\s+([a-z][a-z-]*)', path.read_text())}
        self.assertEqual(commands, {'wait', 'status', 'explain'})


class Table(unittest.TestCase):
    def test_decision_table(self):
        rows, other = {}, []
        for line in (ROOT / 'skills/kstack-finish/references/watch.md').read_text().splitlines():
            if not line.startswith('|') or line.startswith('| Decision') or set(line) <= set('|- '):
                continue
            for item in line.split('|')[1].split(','):
                match = re.fullmatch(r'\s*([A-Z_]+(?: / [A-Z_]+)*) \((\d+)\)\s*', item)
                if match is None:
                    other.append(item.strip())
                    continue
                for name in match[1].split(' / '):
                    self.assertNotIn(name, rows)
                    rows[name] = int(match[2])
        self.assertEqual(other, ['usage (2)'])
        self.assertEqual(set(rows), set(w.CODES))
        for name, code in rows.items():
            with self.subTest(decision=name):
                self.assertEqual(code, w.CODES[name])
