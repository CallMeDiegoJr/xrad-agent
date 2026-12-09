"""Export a role assignment for a target harness.

Every target returns one human-usable document (str). Multi-file targets
(Claude Code, Codex) are emitted as clearly delimited per-file blocks — the
tool never fabricates a single-file schema that the harness would reject.

Only concrete model IDs are exported: entries sourced from env key names or
CLI presence (``provider/detected``, ``ollama/local``) are access hints, not
resolvable models, and are never written into a harness config.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import _core
    from . import recommend as _recommend
else:
    import _core  # type: ignore[no-redef]
    import recommend as _recommend  # type: ignore[no-redef]

_TARGETS = ("opencode", "claude", "codex", "generic")
_REVIEW_ROLES = ("CREATIVE", "TECHNICAL", "SUPERVISOR")
_AUDIT_NAMESPACE = "xrad-audit"
_AUDIT_OUTPUT_CAP = 4000
# Sources that carry a real, resolvable model ID. env and ollama entries are
# synthetic hints ("provider/detected", "ollama/local") and must not be
# exported as if a harness could load them.
_EXPORTABLE_SOURCES = ("opencode", "declared", "codex")

# Descriptions OpenCode and Claude Code show when an agent is selected.
_AGENT_DESCRIPTIONS = {
    "CREATIVE": "Art direction and visual work.",
    "TECHNICAL": "Intermediate code review and hardening rounds.",
    "SUPERVISOR": "Read-only final review of completed work; invoked once.",
    "ECO": "Cost-minimal mode: never delegate.",
}


def _role_key(role: str) -> str:
    return role.lower()


def _share(low: float, high: float) -> str:
    # ASCII hyphen: legacy Windows consoles render U+2013 as a replacement glyph.
    return f"{int(low * 100)}-{int(high * 100)}%"


def _toml_str(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
    )
    return f'"{escaped}"'


def _toml_unescape(raw: str) -> str:
    return raw.replace('\\"', '"').replace("\\\\", "\\").replace("\\n", "\n")


def _exportable(model: Optional[_core.ModelInfo]) -> bool:
    return model is not None and model.source in _EXPORTABLE_SOURCES


def _concrete(
    assignment: Dict[str, Optional[_core.ModelInfo]]
) -> Dict[str, Optional[_core.ModelInfo]]:
    """Drop synthetic access hints; only real IDs survive into config."""
    return {
        role: (model if _exportable(model) else None)
        for role, model in assignment.items()
    }


def _compat_issues(
    target: str, assignment: Dict[str, Optional[_core.ModelInfo]]
) -> List[_core.ModelInfo]:
    """Distinct IDs detected from an OpenCode config that the target may not resolve."""
    if target == "opencode":
        return []
    seen = set()
    issues: List[_core.ModelInfo] = []
    for model in assignment.values():
        if (
            model is not None
            and model.source == "opencode"
            and model.id not in seen
        ):
            seen.add(model.id)
            issues.append(model)
    return issues


def _compat_header(target: str, issues: Sequence[_core.ModelInfo]) -> List[str]:
    if not issues:
        return []
    return [
        f"> **Compatibility note ({target}).** {len(issues)} model ID(s) below",
        "> were detected from an OpenCode config. "
        + target
        + " resolves models through",
        "> its own registry, so these IDs may not resolve there. Re-declare",
        "> target-native IDs with `--models FAMILY:NAME:IN:OUT`, or verify each",
        "> ID in the target harness before relying on this config.",
        "",
    ]


def _require_primary(
    target: str, assignment: Dict[str, Optional[_core.ModelInfo]]
) -> Dict[str, Optional[_core.ModelInfo]]:
    """Return the concrete assignment or raise when PRIMARY is only a hint."""
    concrete = _concrete(assignment)
    if concrete.get("PRIMARY") is None:
        raise ValueError(
            "no concrete model resolved for PRIMARY (only access hints "
            "detected); declare models with --models FAMILY:NAME:IN:OUT or "
            "add priced models to your harness config"
        )
    return concrete


def _diagnostic(message: str) -> str:
    return (
        "# xrad-agent: no configuration emitted\n\n"
        + message
        + "\n\n"
        + "The detected entries are access hints (env key names, installed\n"
        + "CLIs), not concrete model IDs a harness can resolve. Either:\n\n"
        + "- declare models:\n"
        + "  python scripts/export.py --target <target> "
        + "--models FAMILY:NAME:IN:OUT\n"
        + "- or add priced models to your harness config and re-run detect.\n"
    )


def _audit_alias(
    model: _core.ModelInfo,
) -> Tuple[str, str, Optional[Dict[str, object]]]:
    """Cap a review seat: (alias key, agent model ref, alias entry).

    Capped seats live in their own ``xrad-audit/`` namespace: the key is
    ``xrad-audit/<base-key>``, never the base itself, so a vendor model
    already named ``*-audit`` still gets a guaranteed 4k cap and two seats
    named ``tool`` and ``tool-audit`` never collide. A base that is already
    one of our namespaced seats is reused as-is (``None`` entry): it was
    emitted by this exporter and is capped by construction.

    The alias entry is the documented OpenCode shape plus an explicit
    ``cost``: live probing showed pricing does not inherit from the base
    model, so emitting it keeps OpenCode's spend reports honest for capped
    seats. Capabilities and context limits are unnecessary for a review
    seat.
    """
    base_key = model.id.split("/", 1)[1] if "/" in model.id else model.id
    if base_key.startswith(_AUDIT_NAMESPACE + "/"):
        # Our own capped seat: already guaranteed 4k by this exporter.
        return base_key, model.id, None
    alias_key = f"{_AUDIT_NAMESPACE}/{base_key}"
    return (
        alias_key,
        f"{model.provider}/{alias_key}",
        {
            "modelID": base_key,
            "name": f"{alias_key} (capped review seat)",
            "limit": {"output": _AUDIT_OUTPUT_CAP},
            # The gateway bills real prices; carrying cost keeps OpenCode's
            # own spend reports honest for capped seats.
            "cost": {
                "input": model.input_per_m,
                "output": model.output_per_m,
            },
        },
    )


def export_opencode(assignment: Dict[str, Optional[_core.ModelInfo]]) -> str:
    """JSONC snippet for ~/.config/opencode/opencode.jsonc.

    PRIMARY maps to the top-level default ``model``; the review roles become
    named subagents riding ``-audit`` model aliases with a 4k output cap.
    SUPERVISOR carries V2 ``permissions`` rules denying ``edit`` and ``shell``
    so its read-only policy is enforced, not merely suggested. ECO shares
    PRIMARY and needs no agent.

    Agents are defined under ``agents`` (plural). A custom agent defaults to
    ``mode: "primary"``, so ``mode: "subagent"`` is always set.
    """
    concrete = _require_primary("opencode", assignment)
    primary = concrete["PRIMARY"]
    assert primary is not None

    body: Dict[str, object] = {"model": primary.id, "agents": {}}
    agents = body["agents"]
    assert isinstance(agents, dict)
    alias_models: Dict[str, Dict[str, Dict[str, object]]] = {}
    for role in _REVIEW_ROLES:
        model = concrete.get(role)
        if model is None:
            continue
        alias_key, agent_ref, alias_entry = _audit_alias(model)
        entry: Dict[str, object] = {
            "mode": "subagent",
            "model": agent_ref,
            "description": _AGENT_DESCRIPTIONS[role],
        }
        if role == "SUPERVISOR":
            # Last matching rule wins; deny edit and shell outright.
            entry["permissions"] = [
                {"action": "edit", "resource": "*", "effect": "deny"},
                {"action": "shell", "resource": "*", "effect": "deny"},
            ]
        agents[_role_key(role)] = entry
        if alias_entry is not None:
            alias_models.setdefault(model.provider, {})[alias_key] = alias_entry
    if alias_models:
        body["providers"] = {
            provider: {"models": models}
            for provider, models in alias_models.items()
        }

    header = [
        "// xrad-agent assignment - merge into ~/.config/opencode/opencode.jsonc",
        "// ids are provider-qualified as detected; ECO shares PRIMARY's model.",
        "// SUPERVISOR is read-only by permission, not by instruction alone.",
        "// merge the 'providers' fragment under your provider's existing 'models';",
        "// do not replace the provider block.",
        "// keep your provider's existing options/apiKey/baseURL intact when merging.",
    ]
    return "\n".join(header) + "\n" + json.dumps(body, indent=2, ensure_ascii=True)


def _claude_instructions(role: str) -> List[str]:
    if role == "SUPERVISOR":
        return [
            "You are the SUPERVISOR. Read-only final review of a completed",
            "deliverable, invoked exactly once at the end. Inspect the work and",
            "return a verdict with prioritized findings. You cannot edit files",
            "or run shell commands; the tools field above enforces this.",
        ]
    if role == "TECHNICAL":
        return [
            "You are the TECHNICAL specialist. Intermediate code review and",
            "hardening rounds. Return prioritized findings with file:line;",
            "the primary applies fixes.",
        ]
    if role == "CREATIVE":
        return [
            "You are the CREATIVE specialist. Art direction and visual or",
            "cinematic work. Return direction and proposals; the primary",
            "applies changes.",
        ]
    return [
        "You are the ECO mode. Never delegate; do all work directly.",
    ]


def _claude_cap_note() -> List[str]:
    """Honest per-harness output-cap status for Claude Code exports.

    Claude Code exposes no per-agent output cap: agent frontmatter has no
    max-output field, and the global CLAUDE_CODE_MAX_OUTPUT_TOKENS knob is
    not applied to subagent requests (anthropics/claude-code#25569). Emit
    an advisory instead of config that cannot work.
    """
    return [
        "### Output caps on review seats",
        "",
        "Claude Code exposes **no per-agent output cap**: agent frontmatter has",
        "no max-output field, and the global `CLAUDE_CODE_MAX_OUTPUT_TOKENS`",
        "knob is not applied to subagent requests (anthropics/claude-code#25569).",
        "Do not emit a per-agent max-tokens field; keep review prompts short",
        "and structured so a review round cannot run away. PRIMARY's global",
        "limit stays where you configured it.",
        "",
    ]


def export_claude(assignment: Dict[str, Optional[_core.ModelInfo]]) -> str:
    """Complete Claude Code agent files plus the PRIMARY settings snippet.

    Claude Code requires ``description`` on every file-based subagent and
    keeps instructions in the file body, so each block below is a complete,
    savable agent file — frontmatter and instructions together.
    """
    concrete = _require_primary("claude", assignment)
    primary = concrete["PRIMARY"]
    assert primary is not None

    lines = ["# xrad-agent assignment for Claude Code", ""]
    lines += _compat_header("Claude Code", _compat_issues("claude", assignment))
    lines += [
        "PRIMARY is the default model. Add this to ~/.claude/settings.json:",
        "",
        "```json",
        json.dumps({"model": primary.id}, indent=2),
        "```",
        "",
    ]
    lines += _claude_cap_note()
    lines += [
        "Each role below is a complete subagent file. Save it at the path",
        "shown, exactly as fenced (frontmatter and instructions together).",
        "",
    ]
    for role in ("CREATIVE", "TECHNICAL", "SUPERVISOR", "ECO"):
        model = concrete.get(role)
        if model is None:
            continue
        key = _role_key(role)
        frontmatter = [
            "---",
            f"name: {key}",
            f"description: {_AGENT_DESCRIPTIONS[role]}",
            f"model: {model.id}",
        ]
        if role == "SUPERVISOR":
            # Restrict to read-only tools; no Edit/Write/Bash.
            frontmatter.append("tools: Read, Grep, Glob, WebFetch, WebSearch")
        frontmatter.append("---")
        lines += [f"## ~/.claude/agents/{key}.md", "", "````markdown"]
        lines += frontmatter + [""] + _claude_instructions(role)
        lines += ["````", ""]
    return "\n".join(lines)


def export_codex(assignment: Dict[str, Optional[_core.ModelInfo]]) -> str:
    """One block per Codex file (CLI 0.134.0+).

    Since 0.134.0 Codex rejects [profiles.*] tables inside config.toml as
    legacy; a profile is a separate ~/<name>.config.toml file of top-level
    keys, selected with `codex --profile <name>`. The SUPERVISOR profile sets
    ``sandbox_mode = "read-only"`` so its read-only policy is enforced.
    """
    concrete = _require_primary("codex", assignment)
    primary = concrete["PRIMARY"]
    assert primary is not None

    lines = [
        "# xrad-agent assignment for Codex CLI (0.134.0+)",
        "#",
        "# Each 'file,' block below is a separate file. Save each block at the",
        "# path shown. Roles other than PRIMARY are profiles: launch them with",
        "# `codex --profile <role>`.",
    ]
    lines += _compat_header("Codex", _compat_issues("Codex", assignment))
    lines += ["", "# --- file: ~/.codex/config.toml", f"model = {_toml_str(primary.id)}"]

    for role in _REVIEW_ROLES:
        model = concrete.get(role)
        if model is None:
            continue
        key = _role_key(role)
        block = [f"model = {_toml_str(model.id)}"]
        if role == "SUPERVISOR":
            block.append('sandbox_mode = "read-only"')
        # Codex dropped its output-cap config entirely: support for
        # max_output_tokens was removed and PRs were declined
        # (openai/codex#4138, Nov 2025). Emit the honest advisory into
        # each saved profile instead of a dead key.
        block += [
            "# No per-profile output-cap config exists on Codex:",
            "# model_max_output_tokens was dropped (openai/codex#4138) and is",
            "# not sent on requests. Keep review prompts short and structured",
            "# so a review round cannot run away.",
        ]
        lines += [
            "",
            f"# --- file: ~/.codex/{key}.config.toml",
        ] + block + [f"# usage: codex --profile {key}"]
    lines += [
        "",
        "# ECO shares PRIMARY's model; Codex has no subagent-instruction file",
        "# for it, so no extra profile is emitted.",
    ]
    return "\n".join(lines) + "\n"


def export_generic(assignment: Dict[str, Optional[_core.ModelInfo]]) -> str:
    """Markdown roster: any harness, any tooling, any human.

    Unlike the config targets this never refuses: unresolved hints are shown
    explicitly as ``(unresolved hint)`` rather than as loadable models.
    """
    lines = [
        "# xrad-agent assignment",
        "",
        "| Role | Model | Family | Token share |",
        "| --- | --- | --- | --- |",
    ]
    for role in _core.ROLE_ORDER:
        model = assignment.get(role)
        low, high = _core.ROLE_TOKEN_SHARE[role]
        if model is None:
            model_cell, family = "(not seated)", "-"
        elif _exportable(model):
            model_cell, family = f"`{model.id}`", model.family
        else:
            model_cell, family = "(unresolved hint)", model.family
        lines.append(f"| {role} | {model_cell} | {family} | {_share(low, high)} |")
    lines += [
        "",
        f"> Review seats: cap output at {_AUDIT_OUTPUT_CAP} tokens where your "
        "harness allows.",
    ]
    return "\n".join(lines) + "\n"


def export(
    target: str, assignment: Dict[str, Optional[_core.ModelInfo]]
) -> str:
    if target == "opencode":
        return export_opencode(assignment)
    if target == "claude":
        return export_claude(assignment)
    if target == "codex":
        return export_codex(assignment)
    if target == "generic":
        return export_generic(assignment)
    raise ValueError(f"unknown target: {target}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="export",
        description="Export a role assignment for a target harness.",
    )
    parser.add_argument(
        "--target",
        required=True,
        help="opencode | claude | codex | generic",
    )
    parser.add_argument("--budget", default="balanced")
    parser.add_argument(
        "--out", metavar="PATH", help="write the document to a file (default: stdout)"
    )
    parser.add_argument(
        "--models",
        action="append",
        default=[],
        metavar="FAMILY:NAME:IN:OUT",
        help="declare a model instead of detecting (repeatable)",
    )
    args = parser.parse_args(argv)

    if args.target not in _TARGETS:
        print(
            f"xrad: unknown target '{args.target}' "
            f"(choose from: {', '.join(_TARGETS)})",
            file=sys.stderr,
        )
        return 2
    if args.budget not in _core.BUDGETS:
        print(
            f"xrad: unknown budget '{args.budget}' "
            f"(choose from: {', '.join(_core.BUDGETS)})",
            file=sys.stderr,
        )
        return 2

    try:
        detection = _recommend._build_detection(args.models)
    except ValueError as exc:
        print(f"xrad: {exc}", file=sys.stderr)
        return 2

    assignment = _recommend.recommend(detection, args.budget)

    try:
        document = export(args.target, assignment)
    except ValueError as exc:
        print(f"xrad: {exc}", file=sys.stderr)
        document = _diagnostic(str(exc))
        exit_code = 1
    else:
        issues = _compat_issues(args.target, assignment)
        if issues:
            print(
                f"xrad: warning: {len(issues)} model ID(s) came from an "
                f"OpenCode config; verify they resolve in {args.target}",
                file=sys.stderr,
            )
        exit_code = 0

    if args.out:
        try:
            # newline="\n" keeps exported files stable across platforms.
            with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(document)
        except OSError as exc:
            print(f"xrad: cannot write {args.out}: {exc}", file=sys.stderr)
            return 1
    else:
        sys.stdout.write(document)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
