"""Offline pack structure and safety checks; executable Git scenarios live in test_git.py."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = {
    "kstack", "kstack-setup", "kstack-plan", "kstack-swarm", "kstack-finish",
    "kstack-understand", "kstack-debug", "kstack-review", "kstack-verify",
    "kstack-perf", "kstack-improve", "kstack-eval", "kstack-no-comments",
}


class SkillPackTests(unittest.TestCase):
    def test_complete_roster(self):
        names = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
        self.assertEqual(names, NAMES)

    def test_portable_metadata_and_explicit_invocation(self):
        for name in sorted(NAMES):
            with self.subTest(skill=name):
                directory = ROOT / "skills" / name
                text = (directory / "SKILL.md").read_text()
                self.assertTrue(text.startswith("---\n"))
                frontmatter, body = text[4:].split("\n---\n", 1)
                self.assertIn("name: " + name, frontmatter.splitlines())
                description = re.search(r"^description: (.+)$", frontmatter, re.M)
                assert description is not None, "missing description"
                self.assertLessEqual(len(description.group(1)), 1024)
                self.assertNotIn(": ", description.group(1))
                self.assertIn("disable-model-invocation: true", frontmatter.splitlines())
                self.assertIn("# " + name + "\n", body)
                policy = (directory / "agents" / "openai.yaml").read_text()
                self.assertRegex(policy, r"policy:\s*\n\s+allow_implicit_invocation: false")

    def test_sibling_references_and_common_rules(self):
        for name in sorted(NAMES):
            directory = ROOT / "skills" / name
            text = (directory / "SKILL.md").read_text()
            with self.subTest(skill=name):
                if name != "kstack":
                    self.assertIn("../kstack/SKILL.md", text)
                for ref in re.findall(r"`((?:\.\./|references/)[^`]+)`", text):
                    if "<" not in ref:  # The router also documents a sibling path template.
                        self.assertTrue((directory / ref).is_file(), ref)
        setup = (ROOT / "skills/kstack-setup/SKILL.md").read_text()
        self.assertIn("`references/verify-harness.md`", setup)

    def test_exact_skill_names_and_router_coverage(self):
        router = (ROOT / "skills/kstack/SKILL.md").read_text()
        readme = (ROOT / "README.md").read_text()
        helpers = {p.name for p in (ROOT / "skills").glob("*/scripts/*") if p.is_file()}
        for name in NAMES - {"kstack"}:
            self.assertIn(name, router)
            self.assertIn("[" + name + "](skills/" + name + "/SKILL.md)", readme)
        for path in [ROOT / "README.md", *(ROOT / "skills").rglob("*.md")]:
            text = path.read_text()
            if path == ROOT / "README.md":
                # The retired name is allowed only in the upgrade instructions.
                current, _, upgrade = text.partition("\n## Upgrade\n")
                upgrade, _, rest = upgrade.partition("\n## ")
                text = current + upgrade.replace("kstack-execute", "") + rest
            for name in re.findall(r"\bkstack(?:-[a-z]+)*\b", text):
                self.assertIn(name, NAMES | helpers, str(path))
            for ref in re.findall(r"\]\(([^)]+)\)", text):
                if "://" not in ref:
                    self.assertTrue((path.parent / ref.split("#")[0]).is_file(), ref)

    def test_swarm_replaces_execute_and_finish_links_it(self):
        self.assertFalse((ROOT / "skills/kstack-execute").exists())
        finish = (ROOT / "skills/kstack-finish/SKILL.md").read_text()
        self.assertIn("../kstack-swarm/SKILL.md", finish)

    def test_dispatch_helper_paths_resolve(self):
        reference = ROOT / "skills/kstack/references/dispatch.md"
        for name, skill in (("kstack-models", "kstack-setup"), ("kstack-log", "kstack-swarm")):
            with self.subTest(helper=name):
                paths = re.findall(r"`([^`]+/%s)`" % name, reference.read_text())
                self.assertEqual(len(paths), 1)
                target = (reference.parent / paths[0]).resolve()
                self.assertEqual(target, (ROOT / "skills" / skill / "scripts" / name).resolve())
                self.assertTrue(target.is_file())

    def test_finish_target_set(self):
        finish = (ROOT / "skills/kstack-finish/SKILL.md").read_text()
        targets = re.findall(r"^- `([^`]+)`: .+$", finish, re.M)
        self.assertEqual(set(targets), {"pr-green", "merged", "complete", "deployed"})


if __name__ == "__main__":
    unittest.main()
