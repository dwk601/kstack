"""kstack-doctor reports install drift and never reads the user's config."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

DOCTOR = Path(__file__).resolve().parents[1] / "skills/kstack-setup/scripts/kstack-doctor"


class Doctor(unittest.TestCase):
    def test_install_drift(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp).resolve()
            source, installed = home / "source", home / ".any/agent/skills"
            for name in ("kstack", "kstack-plan"):
                (source / name).mkdir(parents=True)
                (source / name / "SKILL.md").write_text(name)
            shutil.copytree(source, installed)

            def doctor(code):
                result = subprocess.run(
                    [sys.executable, "-B", str(DOCTOR), "--source", str(source)],
                    env={"HOME": str(home)}, capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                rows = [line.split(" | ") for line in result.stdout.splitlines()[1:]]
                return sorted((row[1], row[3]) for row in rows)

            self.assertEqual(doctor(0), [])
            config = home / ".config/kstack/config.json"
            config.parent.mkdir(parents=True)
            config.write_text("private")
            (installed / "kstack/SKILL.md").write_text("edited")
            shutil.rmtree(installed / "kstack-plan")
            (installed / "kstack-old").mkdir()
            self.assertEqual(doctor(1), [("kstack", "divergent"), ("kstack-old", "extra-skill"),
                                         ("kstack-plan", "missing")])
            (installed / "kstack/SKILL.md").unlink()
            (installed / "kstack/SKILL.md").symlink_to(config)
            self.assertIn(("kstack", "unreadable"), doctor(1))
            self.assertEqual(config.read_text(), "private")


if __name__ == "__main__":
    unittest.main()
