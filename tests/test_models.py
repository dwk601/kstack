"""Role routing through the shipped example config."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SETUP = Path(__file__).resolve().parents[1] / "skills/kstack-setup"


class Models(unittest.TestCase):
    def test_role_routing(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "config.json")
            config = json.loads((SETUP / "references/config.example.json").read_text())

            def run(*args, code=0):
                path.write_text(json.dumps(config))
                result = subprocess.run(
                    [sys.executable, "-B", str(SETUP / "scripts/kstack-models"), *args],
                    env=dict(os.environ, KSTACK_CONFIG=str(path)), capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                return result.stdout + result.stderr

            run("validate")
            self.assertIn("disabled", run("cmd", "plan_critic", code=1))
            lanes = [run("cmd", "verifiers", "--index", str(i)).split()[0] for i in range(3)]
            self.assertEqual(lanes, ["AGENT_A", "AGENT_B", "AGENT_A"])
            del config["roles"]["workers"]
            self.assertIn("role workers: not set", run("validate", code=1))


if __name__ == "__main__":
    unittest.main()
