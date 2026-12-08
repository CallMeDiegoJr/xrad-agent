import unittest

from scripts import _core


def make(model_id, inp=1.0, out=2.0, family=None, capability="solid"):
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


class TestFamilyOf(unittest.TestCase):
    def test_family_of(self):
        self.assertEqual(
            _core.family_of("atlascloud/deepseek-ai/deepseek-v4.1-flash"), "deepseek"
        )
        self.assertEqual(_core.family_of("gpt-4o"), "gpt")
        self.assertEqual(_core.family_of("kimi-k3.1-pro"), "kimi")

    def test_family_of_lowercases(self):
        # Providers spell the same family differently; a case split would
        # fake cross-family diversity and seat a sibling as "the other".
        self.assertEqual(
            _core.family_of("atlascloud/DeepSeek-AI/DeepSeek-V4-Pro"), "deepseek"
        )
        self.assertEqual(_core.family_of("atlascloud/Qwen3.5-Max"), "qwen3.5")


class TestTierOf(unittest.TestCase):
    def test_tier_boundaries(self):
        self.assertEqual(_core.tier_of(0.1), "cheap")
        self.assertEqual(_core.tier_of(0.5), "mid")  # boundary inclusive
        self.assertEqual(_core.tier_of(1.0), "mid")
        self.assertEqual(_core.tier_of(2.0), "premium")
        self.assertEqual(_core.tier_of(5.0), "premium")


class TestCapabilityOf(unittest.TestCase):
    def test_capability_heuristic(self):
        self.assertEqual(_core.capability_of("deepseek-v4.1-flash", "mid"), "solid")
        self.assertEqual(_core.capability_of("kimi-k3.1-pro", "premium"), "strong")
        self.assertEqual(_core.capability_of("llama-3-8b", "cheap"), "basic")


class TestScore(unittest.TestCase):
    def test_score_ordering(self):
        cheap = make("fam/cheap-flash", inp=0.1, out=0.2)
        expensive = make("fam/expensive-thing", inp=5.0, out=10.0)
        pool = [cheap, expensive]
        self.assertGreater(
            _core.score(cheap, "cheap", pool),
            _core.score(expensive, "cheap", pool),
        )

    def test_score_unknown_budget(self):
        m = make("fam/m")
        self.assertEqual(_core.score(m, "nope", [m]), 0.0)

    def test_score_pool_equal_prices(self):
        a = make("fam/a", inp=1.0, out=2.0)
        b = make("fam/b", inp=1.0, out=2.0)
        # price_component must be 0.5 for both when all prices tie; score stays finite
        self.assertAlmostEqual(
            _core.score(a, "balanced", [a, b]),
            _core.score(b, "balanced", [a, b]),
        )
        self.assertTrue(0.0 <= _core.score(a, "balanced", [a, b]) <= 1.0)

    def test_unpriced_hint_scores_neutral_on_price(self):
        # env/codex hints carry 0.0 prices. They must not read as "free":
        # price_component 0.5, capability "unknown" = 0.5 -> score 0.5.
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
        self.assertAlmostEqual(_core.score(hint, "cheap", [hint]), 0.5)


class TestSeat(unittest.TestCase):
    def test_seat_returns_all_roles(self):
        models = [
            make("fam/a", inp=0.1, out=0.1, capability="strong"),
            make("fam/b", inp=0.5, out=0.5, capability="strong"),
            make("fam/c", inp=1.0, out=1.0, capability="strong"),
            make("fam/d", inp=2.0, out=2.0, capability="strong"),
        ]
        assignment = _core.seat(models, "balanced")
        self.assertEqual(set(assignment), set(_core.ROLE_ORDER))
        self.assertIs(assignment["PRIMARY"], assignment["ECO"])
        for role in _core.ROLE_ORDER:
            self.assertIsNotNone(assignment[role], role)

    def test_seat_empty(self):
        self.assertEqual(
            _core.seat([], "balanced"), {role: None for role in _core.ROLE_ORDER}
        )

    def test_seat_understocked(self):
        assignment = _core.seat([make("fam/only")], "balanced")
        none_roles = [r for r in _core.ROLE_ORDER if assignment[r] is None]
        self.assertEqual(len(none_roles), 3)
        self.assertEqual(none_roles, ["CREATIVE", "TECHNICAL", "SUPERVISOR"])
        self.assertIsNotNone(assignment["PRIMARY"])
        self.assertIs(assignment["PRIMARY"], assignment["ECO"])

    def test_supervisor_cross_family(self):
        deepseek = [
            make(f"deepseek/ds-{i}", family="deepseek", inp=1.0, out=2.0, capability="strong")
            for i in range(4)
        ]
        kimi = make(
            "moonshot/kimi-k3.1-pro",
            family="kimi",
            inp=2.0,
            out=10.0,
            capability="strong",
        )
        assignment = _core.seat(deepseek + [kimi], "quality")
        self.assertIsNotNone(assignment["TECHNICAL"])
        self.assertIsNotNone(assignment["SUPERVISOR"])
        self.assertEqual(assignment["TECHNICAL"].family, "deepseek")
        self.assertEqual(assignment["SUPERVISOR"].family, "kimi")

    def test_never_seats_unpriced_hint_while_priced_exists(self):
        priced = [
            make("fam/cheap", inp=0.1, out=0.2, capability="strong"),
            make("fam/mid", inp=1.0, out=2.0, capability="solid"),
            make("other/strong", family="other", inp=1.5, out=3.0, capability="strong"),
        ]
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
        assignment = _core.seat(priced + [hint], "cheap")
        for role, model in assignment.items():
            if model is not None:
                self.assertNotEqual(model.source, "env", role)

    def test_no_priced_models_warns(self):
        import io
        from contextlib import redirect_stderr

        hint = _core.ModelInfo(
            id="gpt-5.5",
            provider="codex",
            family="gpt",
            input_per_m=0.0,
            output_per_m=0.0,
            tier="unknown",
            capability="unknown",
            source="codex",
        )
        err = io.StringIO()
        with redirect_stderr(err):
            assignment = _core.seat([hint], "balanced")
        self.assertIn("no priced models", err.getvalue())
        self.assertEqual(assignment["PRIMARY"].id, "gpt-5.5")


class TestRenderJson(unittest.TestCase):
    def test_render_json_uses_ids(self):
        models = [
            make("fam/a", inp=0.1, out=0.1, capability="strong"),
            make("fam/b", inp=0.5, out=0.5, capability="strong"),
        ]
        import json

        parsed = json.loads(_core.render_json(_core.seat(models, "balanced")))
        self.assertEqual(parsed["PRIMARY"], "fam/a")
        self.assertIsNone(parsed["SUPERVISOR"])


if __name__ == "__main__":
    unittest.main()
