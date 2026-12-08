import ast
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
TESTS = REPO / "tests"

LOCAL_MODULES = {"_core", "detect", "recommend", "export"}
try:
    STDLIB_MODULES = sys.stdlib_module_names  # Python 3.10+
except AttributeError:  # pragma: no cover - only on 3.9
    STDLIB_MODULES = frozenset(
        "argparse ast contextlib dataclasses io json os pathlib re shutil "
        "subprocess sys tempfile typing unittest".split()
    )

_SCRIPT_REF = re.compile(r"python scripts/([A-Za-z0-9_-]+)\.py")


class TestDocsReferenceRealFiles(unittest.TestCase):
    def test_skill_commands_exist(self):
        skill = (REPO / "SKILL.md").read_text(encoding="utf-8")
        names = _SCRIPT_REF.findall(skill)
        self.assertGreaterEqual(len(names), 3, "SKILL.md should reference all three CLIs")
        for name in set(names):
            self.assertTrue((SCRIPTS / f"{name}.py").exists(), f"missing scripts/{name}.py")
        self.assertEqual(set(names), {"detect", "recommend", "export"})

    def test_readme_commands_exist(self):
        for filename in ("README.md", "README.fa.md"):
            text = (REPO / filename).read_text(encoding="utf-8")
            names = _SCRIPT_REF.findall(text)
            self.assertGreaterEqual(
                len(names), 3, f"{filename} should show usage for the CLIs"
            )
            for name in set(names):
                self.assertTrue(
                    (SCRIPTS / f"{name}.py").exists(),
                    f"{filename}: missing scripts/{name}.py",
                )

    def test_readme_test_count_matches(self):
        suite = unittest.defaultTestLoader.discover(str(TESTS))
        actual = suite.countTestCases()
        for filename in ("README.md", "README.fa.md"):
            text = (REPO / filename).read_text(encoding="utf-8")
            match = re.search(r"([0-9۰-۹]+)\s*(?:passing|تست)", text)
            self.assertIsNotNone(
                match, f"{filename} should state a passing-test count"
            )
            claimed = int(
                match.group(1).translate(
                    str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
                )
            )
            self.assertEqual(
                claimed,
                actual,
                f"{filename} test count is stale - update it or fix the suite",
            )

    def test_readme_language_tabs_link_each_other(self):
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        persian = (REPO / "README.fa.md").read_text(encoding="utf-8")
        self.assertIn('href="README.fa.md"', readme)
        self.assertIn('href="README.md"', persian)


class TestCliSurfaces(unittest.TestCase):
    def test_every_cli_help_exits_zero(self):
        for name in ("detect", "recommend", "export"):
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / f"{name}.py"), "--help"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, f"{name} --help failed: {result.stderr}")
            self.assertIn("usage:", result.stdout.lower(), f"{name} --help printed no usage")


class TestDependencyFree(unittest.TestCase):
    def test_scripts_import_only_stdlib_or_local(self):
        violations = []
        for path in sorted(SCRIPTS.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    modules = [node.module]
                for module in modules:
                    top = module.split(".")[0]
                    if top not in STDLIB_MODULES and top not in LOCAL_MODULES:
                        violations.append(f"{path.name}: import {module}")
        self.assertEqual(violations, [], "third-party imports found: " + "; ".join(violations))


if __name__ == "__main__":
    unittest.main()
