"""Shared scoring and role-seating for xrad-agent.

Policy constants live here exactly once; the CLIs import them.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

ROLE_ORDER: Tuple[str, ...] = ("PRIMARY", "CREATIVE", "TECHNICAL", "SUPERVISOR", "ECO")

ROLE_TOKEN_SHARE: Dict[str, Tuple[float, float]] = {
    "PRIMARY": (0.65, 0.80),
    "CREATIVE": (0.05, 0.15),
    "TECHNICAL": (0.05, 0.15),
    "SUPERVISOR": (0.03, 0.07),
    "ECO": (0.0, 0.0),
}

BUDGETS: Dict[str, float] = {
    "cheap": 0.9,
    "balanced": 0.6,
    "quality": 0.3,
}

_CAPABILITY_NORM: Dict[str, float] = {
    "basic": 0.0,
    "solid": 0.6,
    "strong": 1.0,
    "unknown": 0.5,
}
_STRONG_MARKERS: Tuple[str, ...] = ("pro", "max", "ultra")
_SOLID_MARKERS: Tuple[str, ...] = ("flash", "mini", "lite")


@dataclass(frozen=True)
class ModelInfo:
    id: str
    provider: str
    family: str
    input_per_m: float
    output_per_m: float
    tier: str
    capability: str
    source: str


@dataclass(frozen=True)
class Detection:
    models: List[ModelInfo]
    harnesses: List[str]


def family_of(model_id: str) -> str:
    """Derive the model family from an id.

    'atlascloud/deepseek-ai/deepseek-v4.1-flash' -> 'deepseek'
    'atlascloud/DeepSeek-AI/DeepSeek-V4-Pro' -> 'deepseek'  (lowercased)
    'gpt-4o' -> 'gpt'
    'kimi-k3.1-pro' -> 'kimi'

    Lowercasing is required: providers spell the same family differently
    ('DeepSeek' vs 'deepseek'), and a case split would fake diversity.
    """
    tail = model_id.rsplit("/", 1)[-1]
    return tail.split("-", 1)[0].lower()


def tier_of(input_per_m: float) -> str:
    if input_per_m < 0.5:
        return "cheap"
    if input_per_m < 2.0:
        return "mid"
    return "premium"


def capability_of(model_id: str, tier: str) -> str:
    if tier == "premium":
        return "strong"
    lower = model_id.lower()
    if any(marker in lower for marker in _STRONG_MARKERS):
        return "strong"
    if tier == "mid" or any(marker in lower for marker in _SOLID_MARKERS):
        return "solid"
    return "basic"


def _is_priced(model: ModelInfo) -> bool:
    """True when the entry carries verified per-token prices.

    env / codex / ollama entries are access hints carrying 0.0 placeholders.
    Treating them as free would let them win seats they cannot fulfil and
    export ids ("anthropic/detected") no harness can resolve.
    """
    return model.source in ("opencode", "declared")


def score(model: ModelInfo, budget: str, pool: Sequence[ModelInfo]) -> float:
    weight = BUDGETS.get(budget)
    if weight is None:
        return 0.0

    priced = [m for m in pool if _is_priced(m)]
    if _is_priced(model) and priced:
        prices = [m.input_per_m + m.output_per_m for m in priced]
        low, high = min(prices), max(prices)
        own = model.input_per_m + model.output_per_m
        price_norm = 0.5 if high == low else (own - low) / (high - low)
        price_component = 1.0 - price_norm
    else:
        # Unpriced hints must not look "free": neutral on price, judged on
        # capability alone. Normalisation runs over priced entries only so a
        # 0.0 placeholder cannot drag the real cheapest model's norm upward.
        price_component = 0.5

    capability = _CAPABILITY_NORM.get(model.capability, 0.5)
    return weight * price_component + (1.0 - weight) * capability


def seat(
    models: Sequence[ModelInfo], budget: str
) -> Dict[str, Optional[ModelInfo]]:
    assignment: Dict[str, Optional[ModelInfo]] = {role: None for role in ROLE_ORDER}
    if not models:
        return assignment

    priced = [m for m in models if _is_priced(m)]
    if priced:
        candidates, norm_pool = priced, priced
    else:
        # Nothing has a verified price: seat what exists and say so, rather
        # than silently exporting placeholder ids as if they were models.
        print(
            "xrad: no priced models found; seats are best-effort, not price-ranked",
            file=sys.stderr,
        )
        candidates, norm_pool = list(models), list(models)

    # Score once against the full candidate pool; shrinking it would move
    # everyone's price_norm.
    ranked = sorted(
        candidates, key=lambda m: score(m, budget, norm_pool), reverse=True
    )

    prices = sorted(m.input_per_m for m in ranked)
    median = prices[len(prices) // 2]
    strong_below = [
        m for m in ranked if m.capability == "strong" and m.input_per_m <= median
    ]
    if strong_below:
        primary = min(strong_below, key=lambda m: (m.input_per_m, m.output_per_m))
    else:
        primary = min(ranked, key=lambda m: (m.input_per_m, m.output_per_m))
    ranked.remove(primary)
    assignment["PRIMARY"] = primary

    assignment["CREATIVE"] = ranked.pop(0) if ranked else None
    technical = ranked.pop(0) if ranked else None
    assignment["TECHNICAL"] = technical

    supervisor: Optional[ModelInfo] = None
    if technical is not None:
        # Same-family fallback is last resort: when PRIMARY and TECHNICAL
        # already differ, look for a third family before giving up.
        anchor_families = {technical.family}
        if primary is not None:
            anchor_families.add(primary.family)
        for index, candidate in enumerate(ranked):
            if candidate.family not in anchor_families:
                supervisor = ranked.pop(index)
                break
    if supervisor is None and ranked:
        supervisor = ranked.pop(0)
    assignment["SUPERVISOR"] = supervisor

    assignment["ECO"] = primary
    return assignment


def render_json(assignment: Dict[str, Optional[ModelInfo]]) -> str:
    return json.dumps(
        {role: (model.id if model else None) for role, model in assignment.items()},
        indent=2,
    )
