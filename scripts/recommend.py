"""Recommend a role seat for every model the user can access."""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional, Sequence

if __package__:
    from . import _core
    from . import detect as _detect
else:
    import _core  # type: ignore[no-redef]
    import detect as _detect  # type: ignore[no-redef]


def _parse_declared(spec: str) -> _core.ModelInfo:
    """Parse one ``family:name:in:out`` declared-model spec.

    ``rsplit(":", 2)`` keeps colons inside the name; the family itself must
    not contain a colon.
    """
    try:
        head, input_s, output_s = spec.rsplit(":", 2)
    except ValueError as exc:
        raise ValueError(
            f"bad declared model '{spec}' (want family:name:in:out)"
        ) from exc
    head = head.strip()
    input_s = input_s.strip()
    output_s = output_s.strip()
    family, separator, name = head.partition(":")
    family = family.strip()
    name = name.strip()
    if not separator or not family or not name:
        raise ValueError(f"bad declared model '{spec}' (want family:name:in:out)")
    try:
        input_per_m = float(input_s)
        output_per_m = float(output_s)
    except ValueError as exc:
        raise ValueError(
            f"bad declared model '{spec}' (prices must be numbers)"
        ) from exc
    tier = _core.tier_of(input_per_m)
    return _core.ModelInfo(
        id=f"{family}/{name}",
        provider=family,
        family=family,
        input_per_m=input_per_m,
        output_per_m=output_per_m,
        tier=tier,
        capability=_core.capability_of(name, tier),
        source="declared",
    )


def recommend(
    det: _core.Detection, budget: str = "balanced"
) -> dict[str, Optional[_core.ModelInfo]]:
    """Seat every detected model into a role. Raises ValueError on bad budget."""
    if budget not in _core.BUDGETS:
        raise ValueError(
            f"unknown budget '{budget}' (choose from: {', '.join(_core.BUDGETS)})"
        )

    # PRIMARY + CREATIVE + TECHNICAL + SUPERVISOR = four real seats.
    if len(det.models) < 4:
        print(
            f"xrad: not enough models ({len(det.models)} detected, 4 seats to fill); "
            "some roles will be unseated",
            file=sys.stderr,
        )

    return _core.seat(det.models, budget)


def render_table(
    assignment: dict[str, Optional[_core.ModelInfo]], det: _core.Detection
) -> str:
    lines = [
        f"{'Role':<11} {'Model':<38} {'Family':<14} {'Tier':<10} Token share",
        "-" * 96,
    ]
    for role in _core.ROLE_ORDER:
        low, high = _core.ROLE_TOKEN_SHARE[role]
        # ASCII hyphen, not an en dash: Windows consoles default to a legacy
        # codepage and would render U+2013 as a replacement glyph.
        share = f"{int(low * 100)}-{int(high * 100)}%"
        model = assignment.get(role)
        if model is None:
            lines.append(f"{role:<11} {'(not seated)':<38} {'-':<14} {'-':<10} {share}")
        else:
            lines.append(
                f"{role:<11} {model.id:<38} {model.family:<14} "
                f"{model.tier:<10} {share}"
            )
    families = sorted({model.family for model in det.models})
    lines.append("")
    lines.append(
        f"Models detected: {len(det.models)} across families: "
        f"{', '.join(families) if families else '(none)'}"
    )
    return "\n".join(lines)


def _build_detection(
    declared_specs: Sequence[str],
) -> _core.Detection:
    if not declared_specs:
        return _detect.detect()
    models: List[_core.ModelInfo] = []
    for spec in declared_specs:
        models.append(_parse_declared(spec))
    return _core.Detection(models=models, harnesses=[])


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="recommend",
        description="Seat the models you can access into harness roles.",
    )
    parser.add_argument(
        "--budget",
        default="balanced",
        help="price weight: cheap | balanced | quality (default: balanced)",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument(
        "--models",
        action="append",
        default=[],
        metavar="FAMILY:NAME:IN:OUT",
        help="declare a model instead of detecting (repeatable)",
    )
    args = parser.parse_args(argv)

    if args.budget not in _core.BUDGETS:
        print(
            f"xrad: unknown budget '{args.budget}' "
            f"(choose from: {', '.join(_core.BUDGETS)})",
            file=sys.stderr,
        )
        return 2

    try:
        detection = _build_detection(args.models)
    except ValueError as exc:
        print(f"xrad: {exc}", file=sys.stderr)
        return 2

    assignment = recommend(detection, args.budget)

    if args.json:
        print(_core.render_json(assignment))
    else:
        print(render_table(assignment, detection))
    return 0


if __name__ == "__main__":
    sys.exit(main())
