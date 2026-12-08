import contextlib
import io
import json
import unittest
from dataclasses import asdict
from pathlib import Path

from scripts import _core, detect

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


class TestStripJsonComments(unittest.TestCase):
    def test_strip_preserves_strings(self):
        text = '{"u": "http://x//y", "//": "keep"}'
        parsed = json.loads(detect.strip_json_comments(text))
        self.assertEqual(parsed, {"u": "http://x//y", "//": "keep"})

    def test_strip_line_and_block(self):
        text = '{\n  // leading comment\n  "a": 1, /* inline */ "b": 2\n}'
        parsed = json.loads(detect.strip_json_comments(text))
        self.assertEqual(parsed, {"a": 1, "b": 2})

    def test_strip_unterminated_block_raises(self):
        with self.assertRaises(ValueError):
            detect.strip_json_comments('{"a": 1 /* never closed')


class TestParseOpencodeConfig(unittest.TestCase):
    def test_reads_costs(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            models = detect.parse_opencode_config(fixture("opencode.jsonc"))
        self.assertEqual(len(models), 1)
        model = models[0]
        self.assertEqual(model.id, "atlascloud/deepseek-ai/deepseek-v4.1-flash")
        self.assertEqual(model.input_per_m, 0.3)
        self.assertEqual(model.output_per_m, 1.2)
        self.assertEqual(model.family, "deepseek")
        self.assertEqual(model.source, "opencode")
        self.assertEqual(model.tier, "cheap")
        self.assertEqual(model.capability, "solid")

    def test_skips_missing_cost(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            models = detect.parse_opencode_config(fixture("opencode.jsonc"))
        self.assertEqual(len(models), 1)
        self.assertIn("skipping", err.getvalue())
        self.assertIn("atlascloud/broken/no-cost-model", err.getvalue())
        self.assertNotIn("atlascloud/broken/no-cost-model", [m.id for m in models])

    def test_singular_provider_key_still_works(self):
        text = (
            '{"provider": {"p": {"models": '
            '{"m-x": {"cost": {"input": 0.1, "output": 0.2}}}}}}'
        )
        with contextlib.redirect_stderr(io.StringIO()):
            models = detect.parse_opencode_config(text)
        self.assertEqual(len(models), 1)
        self.assertEqual(models[0].id, "p/m-x")

    def test_literal_api_key_never_reaches_output(self):
        # Regression: a provider may carry a plaintext settings.apiKey. Only
        # cost is serialised, so the literal must never appear in any output.
        literal = "literal-value-not-a-real-key-1234"
        text = (
            '{"providers": {"p": {"settings": {"apiKey": "'
            + literal
            + '"}, "models": '
            '{"m-x": {"cost": {"input": 0.1, "output": 0.2}}}}}}'
        )
        with contextlib.redirect_stderr(io.StringIO()):
            models = detect.parse_opencode_config(text)
        serialized = json.dumps([asdict(m) for m in models])
        self.assertEqual(len(models), 1)
        self.assertNotIn(literal, serialized)
        self.assertNotIn("apiKey", serialized)


class TestParseClaudeSettings(unittest.TestCase):
    def test_presence_only(self):
        models = detect.parse_claude_settings(fixture("settings.json"))
        providers = {m.provider for m in models}
        self.assertEqual(providers, {"anthropic", "unknown"})
        for model in models:
            self.assertNotIn("sk-ant-placeholder", model.id)
            self.assertNotIn("zzz", model.id)
            self.assertEqual(model.source, "env")
            self.assertEqual(model.tier, "unknown")

    def test_path_and_lang_ignored(self):
        models = detect.parse_claude_settings(fixture("settings.json"))
        ids = [m.id for m in models]
        self.assertFalse(any("PATH" in i or "LANG" in i for i in ids))


class TestDetectEnv(unittest.TestCase):
    def test_value_never_leaked(self):
        models = detect.detect_env({"FAKE_SECRET_API_KEY": "S3CRET"})
        self.assertEqual(len(models), 1)
        self.assertNotIn("S3CRET", models[0].id)

    def test_known_providers(self):
        models = detect.detect_env(
            {
                "OPENAI_API_KEY": "v",
                "DEEPSEEK_API_KEY": "v",
                "ATLASCLOUD_API_KEY": "v",
                "GEMINI_API_KEY": "v",
                "PATH": "/bin",
            }
        )
        providers = {m.provider for m in models}
        self.assertEqual(providers, {"openai", "deepseek", "atlascloud", "google"})


class TestParseCodexConfig(unittest.TestCase):
    def test_model(self):
        models = detect.parse_codex_config(fixture("config.toml"))
        self.assertEqual(len(models), 1)
        self.assertEqual(models[0].id, "gpt-5.2-codex")
        self.assertEqual(models[0].source, "codex")
        self.assertEqual(models[0].family, "gpt")

    def test_comment_only_is_empty(self):
        self.assertEqual(detect.parse_codex_config("# just a comment\n"), [])

    def test_triple_quoted_model_skipped(self):
        # """...""" satisfies the naive quote check and would collapse to a
        # single quote; it must be rejected, not exported as a garbage id.
        text = 'model = """gpt-weird"""\n'
        self.assertEqual(detect.parse_codex_config(text), [])


class TestDetect(unittest.TestCase):
    def test_overrides(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            det = detect.detect(
                paths={
                    "opencode": FIXTURES / "opencode.jsonc",
                    "claude": FIXTURES / "settings.json",
                    "codex": FIXTURES / "config.toml",
                },
                environ={},
                harnesses=[],
            )
        self.assertIsInstance(det, _core.Detection)
        self.assertGreaterEqual(len(det.models), 2)
        self.assertIsInstance(det.harnesses, list)

    def test_missing_files(self):
        det = detect.detect(
            paths={s: Path("/nonexistent/x") for s in ("opencode", "claude", "codex")},
            environ={},
            harnesses=[],
        )
        self.assertEqual(det.models, [])

    def test_invalid_config_does_not_crash(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            det = detect.detect(
                paths={
                    "opencode": FIXTURES / "broken.jsonc",
                    "claude": Path("/nonexistent/x"),
                    "codex": Path("/nonexistent/x"),
                },
                environ={},
                harnesses=[],
            )
        self.assertEqual(det.models, [])
        self.assertIn("skipped", err.getvalue())

    def test_non_utf8_config_does_not_abort_detection(self):
        # A UTF-16/Latin-1 settings file must be skipped, not crash the CLI.
        import tempfile

        directory = Path(tempfile.mkdtemp())
        latin1 = directory / "settings.json"
        # 0xE9 is invalid as a standalone UTF-8 byte -> UnicodeDecodeError.
        latin1.write_bytes("{'env': {'OPENAI_API_KEY': 'é'}}".encode("latin-1"))
        det = detect.detect(
            paths={
                "opencode": Path("/nonexistent/x"),
                "claude": latin1,
                "codex": Path("/nonexistent/x"),
            },
            environ={},
            harnesses=[],
        )
        self.assertEqual(det.models, [])


class TestMain(unittest.TestCase):
    def test_json_output(self):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = detect.main(["--json", "--no-env", "--no-cli"])
        self.assertEqual(code, 0)
        payload = json.loads(out.getvalue())
        self.assertIn("harnesses", payload)
        self.assertIn("models", payload)
        self.assertEqual(payload["harnesses"], [])
        # The warnings went to stderr, never into the JSON payload.
        self.assertNotIn("skipping", out.getvalue())

    def test_text_output(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = detect.main(["--no-env", "--no-cli"])
        self.assertEqual(code, 0)
        self.assertIn("Harnesses", out.getvalue())


if __name__ == "__main__":
    unittest.main()
