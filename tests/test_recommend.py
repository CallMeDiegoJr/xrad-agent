import io
import json
import unittest
from contextlib import redirect_stderr

from scripts import _core, recommend


def make(model_id, inp=1.0, out=2.0, family=None, capability="strong"):
    fam = family if family is not None else _core.family_of(model_id)
    tier = _core.tier_of(inp)
    return _core.ModelInfo(
        id=model_id,
        provider=fam,
        family=fam,
        input_per_m=inp,
        output_per_m=out,
        tier=tier,
        capability=capability,
        source="declared",
    )


def full_pool():
    deepseek = [
        make(f"deepseek/ds-{i}", family="deepseek", inp=1.0, out=2.0)
        for i in range(4)
    ]
    kimi = make("moonshot/kimi-k3.1-pro", family="kimi", inp=2.0, out=10.0)
    return _core.Detection(models=deepseek + [kimi], harnesses=["opencode"])


class TestRecommend(unittest.TestCase):
    def test_supervisor_cross_family(self):
        assignment = recommend.recommend(full_pool(), "quality")
        self.assertIsNotNone(assignment["TECHNICAL"])
        self.assertIsNotNone(assignment["SUPERVISOR"])
        self.assertEqual(assignment["TECHNICAL"].family, "deepseek")
        self.assertEqual(assignment["SUPERVISOR"].family, "kimi")

    def test_understocked_notes_and_returns_all_roles(self):
        det = _core.Detection(models=[make("fam/only")], harnesses=["opencode"])
        err = io.StringIO()
        with redirect_stderr(err):
            assignment = recommend.recommend(det, "balanced")
        self.assertEqual(set(assignment), set(_core.ROLE_ORDER))
        self.assertIn("not enough models", err.getvalue())

    def test_unknown_budget_raises(self):
        det = _core.Detection(models=[], harnesses=[])
        with self.assertRaises(ValueError):
            recommend.recommend(det, "nope")


class TestRenderTable(unittest.TestCase):
    def test_includes_token_share(self):
        det = full_pool()
        assignment = recommend.recommend(det, "balanced")
        table = recommend.render_table(assignment, det)
        self.assertIn("65-80%", table)
        self.assertIn("3-7%", table)
        self.assertNotIn("–", table)  # ASCII only: legacy Windows consoles
        self.assertIn("Models detected: 5", table)
        self.assertIn("deepseek", table)
        self.assertIn("kimi", table)

    def test_unseated_role_marked(self):
        det = _core.Detection(models=[make("fam/only")], harnesses=["opencode"])
        err = io.StringIO()
        with redirect_stderr(err):
            table = recommend.render_table(recommend.recommend(det, "balanced"), det)
        self.assertIn("(not seated)", table)


class TestParseDeclared(unittest.TestCase):
    def test_parses_family_name_prices(self):
        model = recommend._parse_declared("myprov/fam:my-model:0.1:0.2")
        self.assertEqual(model.id, "myprov/fam/my-model")
        self.assertEqual(model.family, "myprov/fam")
        self.assertEqual(model.input_per_m, 0.1)
        self.assertEqual(model.output_per_m, 0.2)
        self.assertEqual(model.tier, "cheap")
        self.assertEqual(model.capability, "basic")
        self.assertEqual(model.source, "declared")

    def test_name_may_contain_colons(self):
        model = recommend._parse_declared("fam:na:me:0.1:0.2")
        self.assertEqual(model.id, "fam/na:me")

    def test_strips_surrounding_whitespace(self):
        model = recommend._parse_declared(" openai : gpt-4o : 1 : 2 ")
        self.assertEqual(model.id, "openai/gpt-4o")
        self.assertEqual(model.input_per_m, 1.0)
        self.assertEqual(model.output_per_m, 2.0)

    def test_rejects_missing_fields(self):
        with self.assertRaises(ValueError):
            recommend._parse_declared("no-colons")


class TestMain(unittest.TestCase):
    def test_declared_models_json(self):
        err = io.StringIO()
        out = io.StringIO()
        from contextlib import redirect_stdout

        with redirect_stdout(out), redirect_stderr(err):
            code = recommend.main(
                [
                    "--models",
                    "myprov/fam:my-model:0.1:0.2",
                    "--budget",
                    "cheap",
                    "--json",
                ]
            )
        self.assertEqual(code, 0)
        payload = json.loads(out.getvalue())
        self.assertIn("my-model", payload["PRIMARY"])
        self.assertEqual(payload["ECO"], payload["PRIMARY"])

    def test_unknown_budget_returns_two(self):
        err = io.StringIO()
        with redirect_stderr(err):
            code = recommend.main(["--budget", "nope"])
        self.assertEqual(code, 2)
        self.assertIn("unknown budget", err.getvalue())

    def test_text_output(self):
        out = io.StringIO()
        from contextlib import redirect_stdout

        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = recommend.main(["--models", "fam:name:0.1:0.2"])
        self.assertEqual(code, 0)
        self.assertIn("PRIMARY", out.getvalue())


if __name__ == "__main__":
    unittest.main()
