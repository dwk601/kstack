import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


PACK = Path(__file__).resolve().parents[1] / 'skills'
DOCTOR = PACK / 'kstack-setup/scripts/kstack-doctor'
HELPER = 'kstack-setup/scripts/helper'
AUDIT = '''import os, sys
WRITE = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
MUTATE = {'os.chmod', 'os.chflags', 'os.chown', 'os.utime', 'os.rename', 'os.remove', 'os.rmdir',
          'os.mkdir', 'os.link', 'os.symlink', 'os.truncate', 'shutil.copyfile', 'shutil.copystat',
          'shutil.copytree', 'shutil.move', 'shutil.rmtree', 'shutil.chown'}


def audit(event, args):
    if event == 'open':
        _, mode, flags = args
        if (isinstance(mode, str) and set(mode) & set('wax+')) or (isinstance(flags, int) and flags & WRITE):
            os._exit(98)
    elif event in MUTATE:
        os._exit(98)


sys.addaudithook(audit)
'''


class DoctorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.source = self.home / 'source'
        self.root = self.home / '.agents/skills'
        for name in ('kstack/SKILL.md', 'kstack-setup/agents/openai.yaml', HELPER,
                     'kstack-setup/references/help.md'):
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'original')
        (self.source / HELPER).chmod(0o755)
        (self.source / 'kstack-setup/SKILL.md').write_bytes(b'original')
        shutil.copytree(self.source, self.root)

    def hooked(self, argv, env=None):
        with tempfile.TemporaryDirectory() as hooks:
            Path(hooks, 'sitecustomize.py').write_text(AUDIT)
            return subprocess.run([sys.executable, '-B', *argv], cwd=self.home,
                                  env={'HOME': str(self.home), 'PYTHONPATH': hooks, **(env or {})},
                                  capture_output=True, text=True)

    def invoke(self, *args, code=0, env=None, launcher=()):
        result = self.hooked([*launcher, DOCTOR, *args], env)
        self.assertNotEqual(result.returncode, 98, 'doctor attempted a write or metadata change')
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def rows(self, output):
        header, *lines = output.splitlines()
        self.assertEqual(header, 'root | skill | relpath | status | detail')
        return [dict(zip(header.split(' | '), line.split(' | '))) for line in lines]

    def scan(self, *args, **kwargs):
        return self.rows(self.invoke('--source', self.source, *args, **kwargs))

    def test_clean_and_ignored(self):
        (self.home / '.unused/skills').mkdir(parents=True)
        for name in ('__pycache__/file', 'a.pyc', '.DS_Store'):
            path = self.root / 'kstack' / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
        self.root.chmod(0o555)
        self.addCleanup(self.root.chmod, 0o755)
        self.assertEqual(self.scan(), [])

    def test_repo_defaults_and_self(self):
        copy = self.home / 'copy'
        shutil.copytree(PACK, copy)
        self.assertEqual(self.rows(self.invoke('--root', copy, '--root', PACK)), [])
        self.invoke('--root', code=2)

    def test_links_compare_only_at_target(self):
        for name, prefix in (('.cli', '../../'), ('.config/app', '../../../')):
            root = self.home / name / 'skills'
            root.mkdir(parents=True)
            for skill in self.root.iterdir():
                (root / skill.name).symlink_to(prefix + '.agents/skills/' + skill.name)
        self.assertEqual([r['status'] for r in self.scan()], ['link'] * 4)
        (self.root / HELPER).write_bytes(b'changed')
        findings = [r for r in self.scan(code=1) if r['status'] != 'link']
        self.assertEqual(len(findings), 1)
        self.assertEqual((findings[0]['root'], findings[0]['status']), (str(self.root), 'divergent'))

    def test_external_link_and_broken_link(self):
        external = self.home / 'external'
        (self.root / 'kstack').rename(external)
        (self.root / 'kstack').symlink_to(external)
        (external / 'SKILL.md').write_bytes(b'other')
        shutil.rmtree(self.root / 'kstack-setup')
        (self.root / 'kstack-setup').symlink_to('gone')
        self.assertEqual([r['status'] for r in self.scan(code=1)], ['divergent', 'broken-link'])
        (self.root / 'kstack').unlink()
        self.assertEqual([r['status'] for r in self.scan(code=1)], ['missing', 'broken-link'])

    def test_same_name_link_outside_checked_roots(self):
        clone = self.home / 'clone/kstack-setup'
        clone.parent.mkdir()
        skill = self.root / 'kstack-setup'
        skill.rename(clone)
        skill.symlink_to(clone)
        (clone / 'SKILL.md').write_bytes(b'other')
        self.assertEqual([(r['skill'], r['relpath'], r['status']) for r in self.scan(code=1)],
                         [('kstack-setup', 'SKILL.md', 'divergent')])

    def test_discover_only_dangling_entry(self):
        for name in ('kstack', 'kstack-setup'):
            root = self.home / ('.' + name) / 'skills'
            root.mkdir(parents=True)
            (root / name).symlink_to('gone')
            rows = [r for r in self.scan(code=1) if r['root'] == str(root)]
            self.assertEqual([(r['skill'], r['status']) for r in rows if r['skill'] == name],
                             [(name, 'broken-link')])

    def test_xdg_discovery(self):
        config = self.home / 'custom-config'
        root = config / 'app/skills'
        shutil.copytree(self.source, root)
        (root / HELPER).unlink()
        self.assertEqual(self.scan(), [])
        rows = self.scan(env={'XDG_CONFIG_HOME': str(config)}, code=1)
        self.assertEqual([(r['root'], r['relpath'], r['status']) for r in rows],
                         [(str(root), 'scripts/helper', 'missing')])

    def test_config_never_opened_even_through_skill_links(self):
        default = self.home / '.config/kstack/config.json'
        default.parent.mkdir(parents=True)
        override = self.home / 'private.json'
        for config, rel in ((default, 'kstack/SKILL.md'), (override, HELPER)):
            config.write_bytes(b'{"private": true}')
            path = self.root / rel
            path.unlink()
            path.symlink_to(config)
        # Audit only the doctor process, not the fixture integrity snapshots.
        guard = '''
import os, runpy, sys
protected = {os.path.expanduser('~/.config/kstack/config.json'), os.environ['KSTACK_CONFIG']}
def audit(event, args):
    if event == 'open' and not isinstance(args[0], int):
        if os.path.realpath(os.fsdecode(args[0])) in protected:
            os._exit(99)
sys.addaudithook(audit)
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
'''
        rows = self.scan(env={'KSTACK_CONFIG': str(override)}, launcher=('-c', guard), code=1)
        self.assertCountEqual([(r['relpath'], r['status']) for r in rows],
                              [('SKILL.md', 'unreadable'), ('scripts/helper', 'unreadable')])

    def test_copy_findings(self):
        (self.root / HELPER).chmod(0o644)
        (self.root / 'kstack/extra').touch()
        (self.root / 'kstack-old').mkdir()
        (self.root / 'kstack-setup/SKILL.md').write_bytes(b'changed')
        (self.root / 'kstack-setup/references/help.md').unlink()
        shutil.rmtree(self.root / 'kstack-setup/agents')  # one row, not one per descendant
        self.assertCountEqual([(r['relpath'], r['status']) for r in self.scan(code=1)], [
            ('scripts/helper', 'mode'), ('extra', 'extra'), ('.', 'extra-skill'),
            ('SKILL.md', 'divergent'), ('references/help.md', 'missing'),
            ('agents', 'missing')])

    def test_default_discovery_finds_legacy_only_pi_root(self):
        legacy = self.home / '.pi/agent/skills'
        (legacy / 'kstack-old').mkdir(parents=True)
        self.assertIn((str(legacy), 'kstack-old', 'extra-skill'),
                      [(r['root'], r['skill'], r['status']) for r in self.scan(code=1)])

    def test_missing_file(self):
        (self.root / HELPER).unlink()
        self.assertEqual([r['status'] for r in self.scan(code=1)], ['missing'])

    def test_unreadable(self):
        path = self.root / HELPER
        path.chmod(0)
        self.addCleanup(path.chmod, 0o755)
        self.assertEqual([r['status'] for r in self.scan(code=1)], ['unreadable'])
