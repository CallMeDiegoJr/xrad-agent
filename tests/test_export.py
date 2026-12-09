import dataclasses
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import _core, export as _export

if _export.__package__:
    from scripts import detect as _detect
else:
    import detect as _detect  # pragma: no cover


def mk(model_id, family):
    tier = _core.tier_of(1.0)
    return _core.ModelInfo(
        id=model_id,
        provider=family,
        family=family,
        input_per_m=1.0,
        output_per_m=2.0,
        tier=tier,
        capability="strong",
        source="declared",
    )


def make_assignment():
    primary = mk("fam/primary", "fam")
    return {
        "PRIMARY": primary,
        "CREATIVE": mk("fam/creative", "fam"),
        "TECHNICAL": mk("fam/tech", "fam"),
        "SUPERVISOR": mk("other/supervisor", "other"),
        "ECO": primary,
    }


class TestTomlString(unittest.TestCase):
    def test_escapes_quote(self):
        self.assertEqual(_export._toml_str('a"b'), '"a\\"b"')

    def test_escapes_backslash(self):
        self.assertEqual(_export._toml_str("a\\b"), '"a\\\\b"')

    def test_unescape_round_trip(self):
        original = 'myprov/f#"x"'
        encoded = _export._toml_str(original)[1:-1]
        self.assertEqual(_export._toml_unescape(encoded), original)


class TestExportOpencode(unittest.TestCase):
    def test_valid_jsonc(self):
        text = _export.export_opencode(make_assignment())
        parsed = json.loads(_detect.strip_json_comments(text))
        self.assertEqual(parsed["model"], "fam/primary")
        # V2 schema: "agents" plural, mode must be explicit. Reviewer seats
        # ride capped -audit aliases; PRIMARY keeps the uncapped base model.
        self.assertEqual(
            parsed["agents"]["creative"]["model"], "fam/xrad-audit/creative"
        )
        self.assertEqual(parsed["agents"]["creative"]["mode"], "subagent")
        self.assertEqual(parsed["agents"]["technical"]["model"], "fam/xrad-audit/tech")
        self.assertEqual(parsed["agents"]["technical"]["mode"], "subagent")
        self.assertEqual(
            parsed["agents"]["supervisor"]["model"], "other/xrad-audit/supervisor"
        )
        self.assertEqual(parsed["agents"]["supervisor"]["mode"], "subagent")
        # Each agent carries a description OpenCode shows to the choosing model.
        for role in ("creative", "technical", "supervisor"):
            self.assertTrue(parsed["agents"][role]["description"], role)
        # SUPERVISOR is read-only by permission, not prose: edit and shell denied.
        perms = parsed["agents"]["supervisor"]["permissions"]
        denied = {(p["action"], p["effect"]) for p in perms}
        self.assertIn(("edit", "deny"), denied)
        self.assertIn(("shell", "deny"), denied)
        # Other reviewers keep default tool access.
        self.assertNotIn("permissions", parsed["agents"]["creative"])

    def test_none_roles_omitted(self):
        assignment = {"PRIMARY": mk("fam/p", "fam"), "ECO": mk("fam/p", "fam")}
        parsed = json.loads(
            _detect.strip_json_comments(_export.export_opencode(assignment))
        )
        self.assertNotIn("creative", parsed.get("agents", {}))


class TestAuditCapOpencode(unittest.TestCase):
    def test_review_agents_point_at_capped_aliases(self):
        parsed = json.loads(
            _detect.strip_json_comments(_export.export_opencode(make_assignment()))
        )
        for role in ("creative", "technical", "supervisor"):
            ref = parsed["agents"][role]["model"]
            self.assertIn("xrad-audit/", ref, ref)
            prov, _, key = ref.partition("/")
            entry = parsed["providers"][prov]["models"][key]
            self.assertEqual(entry["modelID"], key[len("xrad-audit/") :])
            self.assertEqual(entry["limit"]["output"], 4000)
            self.assertIn("audit", entry["name"])
            # Pricing must survive the alias or reviewers report $0 spend.
            self.assertEqual(entry.get("cost"), {"input": 1.0, "output": 2.0})

    def test_slash_tail_preserved(self):
        base = dataclasses.replace(
            mk("atlascloud/deepseek-ai/deepseek-v4.1-flash", "deepseek"),
            provider="atlascloud",
        )
        parsed = json.loads(
            _detect.strip_json_comments(
                _export.export_opencode(
                    {"PRIMARY": base, "TECHNICAL": base, "ECO": base}
                )
            )
        )
        alias = parsed["providers"]["atlascloud"]["models"][
            "xrad-audit/deepseek-ai/deepseek-v4.1-flash"
        ]
        self.assertEqual(alias["modelID"], "deepseek-ai/deepseek-v4.1-flash")
        self.assertEqual(
            parsed["agents"]["technical"]["model"],
            "atlascloud/xrad-audit/deepseek-ai/deepseek-v4.1-flash",
        )

    def test_already_audit_base_never_self_aliases(self):
        base = mk("prov/tool-audit", "prov")
        parsed = json.loads(
            _detect.strip_json_comments(
                _export.export_opencode(
                    {"PRIMARY": base, "TECHNICAL": base, "ECO": base}
                )
            )
        )
        # A pre-suffixed vendor base still gets its own capped alias; it is
        # never reused uncapped and never aliased onto itself.
        self.assertEqual(
            parsed["agents"]["technical"]["model"],
            "prov/xrad-audit/tool-audit",
        )
        entry = parsed["providers"]["prov"]["models"]["xrad-audit/tool-audit"]
        self.assertEqual(entry["modelID"], "tool-audit")
        self.assertEqual(entry["limit"]["output"], 4000)
        for models in parsed.get("providers", {}).values():
            for key, item in models.get("models", {}).items():
                self.assertNotEqual(item.get("modelID"), key, key)

    def test_tool_and_tool_audit_pair_do_not_collide(self):
        tool = mk("prov/tool", "prov")
        pre_suffixed = mk("prov/tool-audit", "prov")
        parsed = json.loads(
            _detect.strip_json_comments(
                _export.export_opencode(
                    {
                        "PRIMARY": tool,
                        "CREATIVE": tool,
                        "TECHNICAL": pre_suffixed,
                        "ECO": tool,
                    }
                )
            )
        )
        creative_ref = parsed["agents"]["creative"]["model"]
        technical_ref = parsed["agents"]["technical"]["model"]
        self.assertNotEqual(creative_ref, technical_ref)
        self.assertEqual(creative_ref, "prov/xrad-audit/tool")
        self.assertEqual(technical_ref, "prov/xrad-audit/tool-audit")
        for ref in (creative_ref, technical_ref):
            prov, _, key = ref.partition("/")
            alias = parsed["providers"][prov]["models"][key]
            self.assertEqual(alias["limit"]["output"], 4000)
            self.assertNotEqual(alias["modelID"], key)

    def test_preexisting_namespace_input_gets_fresh_capped_alias(self):
        # An arbitrary pre-existing `prov/xrad-audit/tool` id proves nothing
        # about a cap: it must still get its own fresh, non-self alias.
        base = mk("prov/xrad-audit/tool", "prov")
        parsed = json.loads(
            _detect.strip_json_comments(
                _export.export_opencode(
                    {"PRIMARY": base, "TECHNICAL": base, "ECO": base}
                )
            )
        )
        self.assertEqual(
            parsed["agents"]["technical"]["model"],
            "prov/xrad-audit/xrad-audit/tool",
        )
        entry = parsed["providers"]["prov"]["models"]["xrad-audit/xrad-audit/tool"]
        self.assertEqual(entry["modelID"], "xrad-audit/tool")
        self.assertEqual(entry["limit"]["output"], 4000)
        self.assertNotEqual(entry["modelID"], "xrad-audit/xrad-audit/tool")

    def test_header_tells_user_to_merge_providers_fragment(self):
        text = _export.export_opencode(make_assignment())
        header = text.split("{", 1)[0].lower()
        self.assertIn("merge", header)
        self.assertIn("do not replace", header)


class TestExportClaude(unittest.TestCase):
    def test_primary_settings_snippet(self):
        text = _export.export_claude(make_assignment())
        self.assertIn('"model": "fam/primary"', text)
        self.assertIn("settings.json", text)

    def test_subagent_frontmatter(self):
        text = _export.export_claude(make_assignment())
        self.assertIn(".claude/agents/creative.md", text)
        self.assertIn("name: creative", text)
        self.assertIn("description: Art direction and visual work.", text)
        self.assertIn("model: fam/creative", text)
        self.assertIn("name: supervisor", text)
        self.assertIn("description: Read-only final review", text)
        self.assertIn("model: other/supervisor", text)

    def test_supervisor_file_is_complete_and_read_only(self):
        text = _export.export_claude(make_assignment())
        # description is required for file-based Claude subagents.
        self.assertIn("tools: Read, Grep, Glob, WebFetch, WebSearch", text)
        # Instructions live inside the agent file body, not as prose around it.
        self.assertIn("You are the SUPERVISOR", text)
        self.assertIn("cannot edit files", text)
        self.assertIn("the tools field above enforces this", text)

    def test_eco_marked_never_delegate(self):
        text = _export.export_claude(make_assignment())
        self.assertIn("never delegate", text)


class TestAuditCapClaudeGeneric(unittest.TestCase):
    def test_claude_advises_instead_of_faking_a_cap(self):
        text = _export.export_claude(make_assignment())
        self.assertIn("no per-agent output cap", text)
        self.assertIn("claude-code#25569", text)
        self.assertNotIn("maxOutputTokens:", text)
        self.assertNotIn('"max_tokens"', text)

    def test_generic_ends_with_cap_reminder(self):
        text = _export.export_generic(make_assignment())
        self.assertIn("4000", text)
        self.assertTrue(text.rstrip().endswith("allows."), text[-80:])


def split_codex_files(document):
    """Split the codex export into {path: body} using its file markers."""
    files = {}
    current = None
    for line in document.splitlines():
        if line.startswith("# --- file: "):
            current = line[len("# --- file: ") :].strip()
            files[current] = []
        elif current is not None:
            files[current].append(line)
    return {path: "\n".join(body).strip() for path, body in files.items()}


class TestExportCodex(unittest.TestCase):
    def test_every_block_is_valid_toml(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest("tomllib requires Python 3.11+")
        files = split_codex_files(_export.export_codex(make_assignment()))
        self.assertIn("~/.codex/config.toml", files)
        self.assertIn("~/.codex/creative.config.toml", files)
        for path, body in files.items():
            parsed = tomllib.loads(body)
            self.assertIn("model", parsed, path)

    def test_base_model_and_profile_models(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest("tomllib requires Python 3.11+")
        files = split_codex_files(_export.export_codex(make_assignment()))
        base = tomllib.loads(files["~/.codex/config.toml"])
        creative = tomllib.loads(files["~/.codex/creative.config.toml"])
        technical = tomllib.loads(files["~/.codex/technical.config.toml"])
        self.assertEqual(base["model"], "fam/primary")
        self.assertEqual(creative["model"], "fam/creative")
        self.assertEqual(technical["model"], "fam/tech")

    def test_quoting_round_trip(self):
        model = mk('myprov/f#"x"', "myprov/f")
        files = split_codex_files(_export.export_codex({"PRIMARY": model, "ECO": model}))
        body = files["~/.codex/config.toml"]
        self.assertIn('myprov/f#\\"x\\"', body)
        model_lines = [l for l in body.splitlines() if l.startswith("model = ")]
        self.assertEqual(len(model_lines), 1)
        raw = model_lines[0][len("model = ") :][1:-1]
        self.assertEqual(_export._toml_unescape(raw), 'myprov/f#"x"')

    def test_no_legacy_profiles_tables(self):
        # Codex 0.134.0+ rejects [profiles.*] inside config.toml; the export
        # must use separate profile files, never the removed table syntax.
        document = _export.export_codex(make_assignment())
        self.assertNotIn("[profiles.", document)
        self.assertIn("--profile creative", document)

    def test_supervisor_profile_read_only(self):
        files = split_codex_files(_export.export_codex(make_assignment()))
        body = files["~/.codex/supervisor.config.toml"]
        self.assertIn('sandbox_mode = "read-only"', body)
        # Other reviewer profiles keep their normal sandbox.
        self.assertNotIn(
            "sandbox_mode", files["~/.codex/creative.config.toml"]
        )


class TestAuditCapCodex(unittest.TestCase):
    def test_review_profiles_carry_advisory_not_key(self):
        files = split_codex_files(_export.export_codex(make_assignment()))
        for role in ("creative", "technical", "supervisor"):
            body = files[f"~/.codex/{role}.config.toml"]
            # Runs on every supported Python: comments are stripped and each
            # surviving line must be a key = value assignment, so emitted
            # comments cannot hide a malformed profile on 3.9/3.10, where no
            # tomllib is available.
            data_lines = [
                line.strip()
                for line in body.splitlines()
                if line.strip() and not line.strip().startswith("#")
            ]
            for line in data_lines:
                self.assertRegex(line, r'^[A-Za-z0-9_.-]+\s*=\s*.+$', line)
            # Codex dropped max_output_tokens entirely (openai/codex#4138);
            # the exporter must not emit the dead key as if it capped.
            self.assertFalse(
                any("model_max_output_tokens" in line for line in data_lines),
                body,
            )
            self.assertIn("codex#4138", body)
            try:
                import tomllib
            except ImportError:
                continue
            parsed = tomllib.loads(body)
            self.assertNotIn("model_max_output_tokens", parsed)
        base = files["~/.codex/config.toml"]
        self.assertNotIn("model_max_output_tokens", base)

    def test_advisory_names_dropped_support(self):
        document = _export.export_codex(make_assignment())
        self.assertIn("codex#4138", document)
        # The advisory names the dropped config key but never assigns it.
        self.assertIn("model_max_output_tokens", document)
        self.assertNotIn("model_max_output_tokens =", document)


class TestExportGeneric(unittest.TestCase):
    def test_table_with_share(self):
        text = _export.export_generic(make_assignment())
        self.assertIn("65-80%", text)
        self.assertIn("| PRIMARY |", text)
        self.assertIn("`fam/primary`", text)
        self.assertIn("`other/supervisor`", text)

    def test_unseated_marked(self):
        assignment = {"PRIMARY": mk("fam/p", "fam"), "ECO": mk("fam/p", "fam")}
        text = _export.export_generic(assignment)
        self.assertIn("(not seated)", text)


class TestExportDispatch(unittest.TestCase):
    def test_unknown_target_raises(self):
        with self.assertRaises(ValueError):
            _export.export("nope", {})

    def test_all_targets_return_text(self):
        for target in ("opencode", "claude", "codex", "generic"):
            self.assertIsInstance(_export.export(target, make_assignment()), str)


class TestSyntheticAndCompatibility(unittest.TestCase):
    """Adversarial checks independent of the exporter's happy path."""

    @staticmethod
    def hint():
        return _core.ModelInfo(
            id="anthropic/detected",
            provider="anthropic",
            family="anthropic",
            input_per_m=0.0,
            output_per_m=0.0,
            tier="unknown",
            capability="unknown",
            source="env",
        )

    def test_config_targets_refuse_synthetic_primary(self):
        hint = self.hint()
        assignment = {"PRIMARY": hint, "ECO": hint}
        for target in ("opencode", "claude", "codex"):
            with self.assertRaises(ValueError):
                _export.export(target, assignment)

    def test_generic_marks_synthetic_as_unresolved(self):
        hint = self.hint()
        text = _export.export_generic({"PRIMARY": hint, "ECO": hint})
        self.assertIn("(unresolved hint)", text)
        # The synthetic id must never appear as a loadable model.
        self.assertNotIn("anthropic/detected", text)

    def test_diagnostic_points_at_declared_models(self):
        document = _export._diagnostic("boom")
        self.assertIn("no configuration emitted", document)
        self.assertIn("--models FAMILY:NAME:IN:OUT", document)

    def test_compat_header_only_for_non_opencode_targets(self):
        opencode_model = _core.ModelInfo(
            id="atlascloud/deepseek-ai/deepseek-v4.1-flash",
            provider="atlascloud",
            family="deepseek",
            input_per_m=0.3,
            output_per_m=1.2,
            tier="cheap",
            capability="solid",
            source="opencode",
        )
        assignment = {"PRIMARY": opencode_model, "ECO": opencode_model}
        self.assertIn("Compatibility note", _export.export_claude(assignment))
        self.assertNotIn("Compatibility note", _export.export_opencode(assignment))
        self.assertEqual(_export._compat_issues("opencode", assignment), [])
        self.assertEqual(len(_export._compat_issues("codex", assignment)), 1)


class TestMain(unittest.TestCase):
    def test_writes_file(self):
        directory = Path(tempfile.mkdtemp())
        output = directory / "assignment.md"
        with redirect_stderr(io.StringIO()):
            code = _export.main(
                [
                    "--target",
                    "generic",
                    "--out",
                    str(output),
                    "--models",
                    "fam:name:0.1:0.2",
                ]
            )
        self.assertEqual(code, 0)
        self.assertTrue(output.exists())
        self.assertIn("PRIMARY", output.read_text(encoding="utf-8"))

    def test_unknown_target_returns_two(self):
        err = io.StringIO()
        with redirect_stderr(err):
            code = _export.main(["--target", "nope"])
        self.assertEqual(code, 2)
        self.assertIn("unknown target", err.getvalue())

    def test_stdout_default(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = _export.main(
                ["--target", "opencode", "--models", "fam:name:0.1:0.2"]
            )
        self.assertEqual(code, 0)
        self.assertIn("fam/name", out.getvalue())

    def test_hint_only_pool_exits_one_with_diagnostic(self):
        hint = _core.ModelInfo(
            id="anthropic/detected",
            provider="anthropic",
            family="anthropic",
            input_per_m=0.0,
            output_per_m=0.0,
            tier="unknown",
            capability="unknown",
            source="env",
        )
        fake = _core.Detection(models=[hint], harnesses=["claude"])
        out, err = io.StringIO(), io.StringIO()
        with patch.object(_export._recommend, "_build_detection", return_value=fake):
            with redirect_stdout(out), redirect_stderr(err):
                code = _export.main(["--target", "opencode"])
        self.assertEqual(code, 1)
        self.assertIn("no configuration emitted", out.getvalue())
        self.assertIn("--models FAMILY:NAME:IN:OUT", out.getvalue())
        self.assertIn("no concrete model", err.getvalue())

    def test_cross_target_export_warns_and_succeeds(self):
        opencode_model = _core.ModelInfo(
            id="atlascloud/deepseek-ai/deepseek-v4.1-flash",
            provider="atlascloud",
            family="deepseek",
            input_per_m=0.3,
            output_per_m=1.2,
            tier="cheap",
            capability="solid",
            source="opencode",
        )
        fake = _core.Detection(models=[opencode_model], harnesses=["opencode"])
        out, err = io.StringIO(), io.StringIO()
        with patch.object(_export._recommend, "_build_detection", return_value=fake):
            with redirect_stdout(out), redirect_stderr(err):
                code = _export.main(["--target", "codex"])
        self.assertEqual(code, 0)
        self.assertIn("Compatibility note", out.getvalue())
        self.assertIn("verify they resolve in codex", err.getvalue())


if __name__ == "__main__":
    unittest.main()
