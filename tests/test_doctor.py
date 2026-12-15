import hashlib
import json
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


def digest(home):
    result = hashlib.sha256()
    for path in sorted([home, *home.rglob('*')]):
        info = path.lstat()
        result.update(repr((path, info.st_mode, info.st_mtime_ns, info.st_size)).encode())
        if path.is_symlink():
            result.update(os.fsencode(os.readlink(path)))
        elif path.is_file():
            try:
                result.update(path.read_bytes())
            except PermissionError:
                result.update(b'unreadable')
    return result.digest()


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
        (self.source / 'kstack-setup/SKILL.md').write_text(
            '`../kstack/SKILL.md` `python3 scripts/helper` [help](references/help.md)')
        shutil.copytree(self.source, self.root)

    def invoke(self, *args, code=0):
        before = digest(self.home)
        result = subprocess.run([sys.executable, '-B', DOCTOR, *args], cwd=self.home,
                                env={'HOME': str(self.home)}, capture_output=True, text=True)
        self.assertEqual(before, digest(self.home))
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def scan(self, *args, code=0):
        return json.loads(self.invoke('--source', self.source, '--json', *args, code=code))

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
        self.assertEqual(json.loads(self.invoke('--root', copy, '--root', PACK, '--json')), [])
        self.assertIn('root | skill | relpath | status | detail', self.invoke('--root', copy))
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
        self.assertEqual(findings[0]['root'], str(self.root))
        for data in (b'original', b'changed'):
            self.assertIn(hashlib.sha256(data).hexdigest(), findings[0]['detail'])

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

    def test_copy_findings(self):
        (self.root / HELPER).chmod(0o644)
        (self.root / 'kstack/extra').touch()
        (self.root / 'kstack-old').mkdir()
        (self.root / 'kstack-setup/SKILL.md').write_bytes(b'changed')
        for rel in ('references/help.md', 'agents/openai.yaml'):
            (self.root / 'kstack-setup' / rel).unlink()
        self.assertCountEqual([(r['relpath'], r['status']) for r in self.scan(code=1)], [
            ('scripts/helper', 'mode'), ('extra', 'extra'), ('.', 'extra-skill'),
            ('SKILL.md', 'divergent'), ('references/help.md', 'missing'),
            ('agents/openai.yaml', 'missing')])

    def test_missing_and_self_references(self):
        (self.root / HELPER).unlink()
        self.assertEqual([r['status'] for r in self.scan(code=1)], ['missing'])
        (self.source / HELPER).unlink()
        shutil.rmtree(self.source / 'kstack')
        (self.source / 'kstack-setup/references/help.md').unlink()
        rows = self.scan('--root', self.source, code=1)
        self.assertCountEqual([r['relpath'] for r in rows],
                              ['scripts/helper', '../kstack/SKILL.md', 'references/help.md'])

    def test_unreadable(self):
        path = self.root / HELPER
        path.chmod(0)
        self.addCleanup(path.chmod, 0o755)
        self.assertEqual([r['status'] for r in self.scan(code=1)], ['unreadable'])
