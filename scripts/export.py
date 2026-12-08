"""Export a role assignment for a target harness.

Every target returns one human-usable document (str). Multi-file targets
(Claude Code, Codex) are emitted as clearly delimited per-file blocks — the
tool never fabricates a single-file schema that the harness would reject.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Optional, Sequence

if __package__:
    from . import _core
    from . import recommend as _recommend
else:
    import _core  # type: ignore[no-redef]
    import recommend as _recommend  # type: ignore[no-redef]

_TARGETS = ("opencode", "claude", "codex", "generic")
_ROLE_KEYS = ("CREATIVE", "TECHNICAL", "SUPERVISOR", "ECO")

# OpenCode shows an agent's description to the model that chooses subagents.
_AGENT_DESCRIPTIONS = {
    "CREATIVE": "Art direction and visual work.",
    "TECHNICAL": "Intermediate code review and hardening rounds.",
    "SUPERVISOR": "Read-only final review of completed work.",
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


def export_opencode(assignment: Dict[str, Optional[_core.ModelInfo]]) -> str:
    """JSONC snippet for ~/.config/opencode/opencode.jsonc.

    PRIMARY maps to the top-level default ``model``; the review roles become
    named subagents with their own model and a description OpenCode shows to
    the model choosing subagents. ECO shares PRIMARY and needs no agent.

    Agents are defined under ``agents`` (plural, matching OpenCode V2) and
    must carry ``mode: "subagent"`` — a custom agent defaults to primary
    mode, which would let SUPERVISOR become a primary-capable agent.
    """
    primary = assignment.get("PRIMARY")
    body: Dict[str, object] = {}
    if primary is not None:
        body["model"] = primary.id
    agents: Dict[str, object] = {}
    body["agents"] = agents
    for role in ("CREATIVE", "TECHNICAL", "SUPERVISOR"):
        model = assignment.get(role)
        if model is not None:
            agents[_role_key(role)] = {
                "mode": "subagent",
                "model": model.id,
                "description": _AGENT_DESCRIPTIONS[role],
            }

    header = (
        "// xrad-agent assignment - merge into ~/.config/opencode/opencode.jsonc\n"
        "// ids are provider-qualified as detected; ECO shares PRIMARY's model."
    )
    return header + "\n" + json.dumps(body, indent=2, ensure_ascii=True)


def export_claude(assignment: Dict[str, Optional[_core.ModelInfo]]) -> str:
    """Document for Claude Code: a settings.json snippet plus agent files.

    Claude Code keeps the default model in settings.json and each subagent's
    model in its own .claude/agents/<role>.md frontmatter, so no single JSON
    file can hold the whole assignment.
    """
    primary = assignment.get("PRIMARY")
    primary_snippet = json.dumps(
        {"model": primary.id} if primary is not None else {}, indent=2
    )
    lines = [
        "# xrad-agent assignment for Claude Code",
        "",
        "PRIMARY is the default model. Add this to ~/.claude/settings.json:",
        "",
        "```json",
        primary_snippet,
        "```",
        "",
        "Each remaining role becomes a subagent file. Create the file at the",
        "path shown, paste the frontmatter, then add that role's instructions:",
        "",
    ]
    for role in _ROLE_KEYS:
        model = assignment.get(role)
        if model is None:
            continue
        lines += [
            f"## .claude/agents/{_role_key(role)}.md",
            "",
            "```yaml",
            "---",
            f"name: {_role_key(role)}",
            f"model: {model.id}",
            "---",
            "```",
            "",
        ]
        if role == "ECO":
            lines += ["Instructions: never delegate; do the work directly.", ""]
        elif role == "SUPERVISOR":
            lines += ["Instructions: read-only final review, invoked once.", ""]
        else:
            lines += [f"Instructions: {role.title()} duties.", ""]
    return "\n".join(lines)


def export_codex(assignment: Dict[str, Optional[_core.ModelInfo]]) -> str:
    """One block per Codex file (CLI 0.134.0+).

    Since 0.134.0 Codex rejects [profiles.*] tables inside config.toml as
    legacy; a profile is a separate ~/<name>.config.toml file of top-level
    keys, selected with `codex --profile <name>`. Each block below is one
    such file.
    """
    lines = [
        "# xrad-agent assignment for Codex CLI (0.134.0+)",
        "#",
        "# Each 'file:' block below is a separate file. Save each block at the",
        "# path shown. Roles other than PRIMARY are profiles: launch them with",
        "# `codex --profile <role>`.",
    ]
    primary = assignment.get("PRIMARY")
    if primary is not None:
        lines += ["", "# --- file: ~/.codex/config.toml", f"model = {_toml_str(primary.id)}"]

    for role in ("CREATIVE", "TECHNICAL", "SUPERVISOR"):
        model = assignment.get(role)
        if model is None:
            continue
        key = _role_key(role)
        lines += [
            "",
            f"# --- file: ~/.codex/{key}.config.toml",
            f"model = {_toml_str(model.id)}",
            f"# usage: codex --profile {key}",
        ]
    lines += [
        "",
        "# ECO shares PRIMARY's model; Codex has no subagent-instruction file",
        "# for it, so no extra profile is emitted.",
    ]
    return "\n".join(lines) + "\n"


def export_generic(assignment: Dict[str, Optional[_core.ModelInfo]]) -> str:
    """Markdown roster: any harness, any tooling, any human."""
    lines = [
        "# xrad-agent assignment",
        "",
        "| Role | Model | Family | Token share |",
        "| --- | --- | --- | --- |",
    ]
    for role in _core.ROLE_ORDER:
        model = assignment.get(role)
        low, high = _core.ROLE_TOKEN_SHARE[role]
        model_cell = f"`{model.id}`" if model is not None else "(not seated)"
        family = model.family if model is not None else "-"
        lines.append(f"| {role} | {model_cell} | {family} | {_share(low, high)} |")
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
    document = export(args.target, assignment)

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
    return 0


if __name__ == "__main__":
    sys.exit(main())
