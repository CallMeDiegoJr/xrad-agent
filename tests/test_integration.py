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


class TestSkillPolicy(unittest.TestCase):
    def test_skill_caps_review_outputs(self):
        skill = (REPO / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("output cap", skill)
        conventions = (REPO / "references" / "exports.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Output caps on review seats", conventions)
        self.assertIn("model_max_output_tokens", conventions)
        self.assertIn("-audit", conventions)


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


class TestReadmeNativeDesign(unittest.TestCase):
    """Structure of the native, asset-free README redesign (2026-12-09)."""

    def readme(self, name):
        return (REPO / name).read_text(encoding="utf-8")

    def count_claims(self, text):
        hits = re.findall(r"([0-9۰-۹]+)\s*(?:tests?\s+)?passing", text)
        hits += re.findall(r"([0-9۰-۹]+)\s*تست", text)
        table = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
        return [int(hit.translate(table)) for hit in hits]

    def prose_lines(self, text):
        in_fence = False
        for lineno, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if line.startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence or not line:
                continue
            if line.startswith(("<", "![", "|", "<!--")):
                continue
            line = re.sub(r"^>\s*\[![A-Z]+\]\s*", "", line)
            body = line.lstrip("#>*-_` ")
            if body:
                yield lineno, body

    def test_en_layout(self):
        text = self.readme("README.md")
        for marker in (
            'align="center"', 'img.shields.io/badge/', '> [!IMPORTANT]', '> [!TIP]',
            '<details>', 'docs/images/xrad-hero.png', 'atlascloud.ai?ref=XE67Q5',
            'referral', 'python scripts/recommend.py --budget cheap', 'PRIMARY',
            'It composes with orchestration',
            '## Capped review seats', 'model_max_output_tokens', '-audit',
        ):
            self.assertIn(marker, text, f"README.md missing {marker!r}")
        for cell in ("Runs", "Answers", "Installs as", "Works with your setup"):
            self.assertIn(f"| **{cell}**", text, f"comparison row {cell!r} missing")
        self.assertNotRegex(
            text, r"(?i)\bwe\b", "solo maintainer - no plural first person in EN"
        )
        actual = unittest.defaultTestLoader.discover(str(TESTS)).countTestCases()
        claims = self.count_claims(text)
        self.assertTrue(claims, "README.md states no test count")
        self.assertTrue(all(c == actual for c in claims),
                        f"README.md count claims {claims} != suite {actual}")
        images = REPO / "docs" / "images"
        self.assertTrue((images / "xrad-hero.png").exists(), "hero image missing")
        for old in ("xrad-flow.png", "xrad-flow-dark.svg", "xrad-flow-light.svg"):
            self.assertFalse((images / old).exists(), f"old hero {old} still present")

    def test_fa_layout(self):
        text = self.readme("README.fa.md")
        for marker in (
            'align="center"', 'img.shields.io/badge/', '> [!IMPORTANT]', '> [!TIP]',
            '<details>', 'docs/images/xrad-hero.png', 'atlascloud.ai?ref=XE67Q5',
            'رفرال', 'python scripts/recommend.py --budget cheap', 'PRIMARY', 'خرد',
            'href="#نصب"', 'href="#وضعیت"',
            '<p align="center" dir="rtl"><a href="README.fa.md"><b>فارسی</b></a>',
            '## صندلی‌های بازبینِ سقف‌دار', 'model_max_output_tokens', 'سقف',
        ):
            self.assertIn(marker, text, f"README.fa.md missing {marker!r}")
        self.assertNotIn('href="#install"', text, "Persian badges must use Persian anchors")
        self.assertNotIn('href="#status"', text, "Persian badges must use Persian anchors")
        for marker in ("اکس‌راد", "اکس راد", "ایکس‌راد", "ایکس راد"):
            self.assertNotIn(marker, text, "Persian prose must say خرد")
        for cell in ("اجرا می‌کنه", "جواب می‌ده", "نصب می‌شه", "با چیدمانِ فعلی"):
            self.assertIn(f"| **{cell}**", text, f"comparison row {cell!r} missing")
        self.assertNotIn(
            "داشتیم", text, "solo maintainer - no first-person plural in Persian"
        )
        actual = unittest.defaultTestLoader.discover(str(TESTS)).countTestCases()
        claims = self.count_claims(text)
        self.assertTrue(claims, "README.fa.md states no test count")
        self.assertTrue(all(c == actual for c in claims),
                        f"README.fa.md count claims {claims} != suite {actual}")

    def test_fa_prose_starts_with_persian(self):
        bad = [
            (lineno, body)
            for lineno, body in self.prose_lines(self.readme("README.fa.md"))
            if not re.match(r"[\u0600-\u06FF]", body[0])
        ]
        self.assertEqual(
            bad, [],
            "lines must start with a Persian character: "
            + "; ".join(f"{n}:{b[:24]!r}" for n, b in bad),
        )


if __name__ == "__main__":
    unittest.main()
