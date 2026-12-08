"""Detect models the user can access.

Sources: harness configs (OpenCode / Claude Code / Codex), env key *names*
(presence only — values are never read), and installed CLIs. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence

if __package__:
    from . import _core
else:
    import _core  # type: ignore[no-redef]

# Key-name suffixes that indicate a model provider credential. Only the NAME is
# inspected; the value is never read, copied, printed or transmitted.
_KEY_SUFFIXES = ("_API_KEY", "_TOKEN")

_PROVIDER_BY_PREFIX: Dict[str, str] = {
    "ANTHROPIC": "anthropic",
    "OPENAI": "openai",
    "GOOGLE": "google",
    "GEMINI": "google",
    "DEEPSEEK": "deepseek",
    "GROQ": "groq",
    "OPENROUTER": "openrouter",
    "ATLASCLOUD": "atlascloud",
    "TOGETHER": "together",
    "MISTRAL": "mistral",
    "XAI": "xai",
    "MOONSHOT": "moonshot",
    "ZHIPUAI": "zai",
    "ZAI": "zai",
    "QWEN": "qwen",
    "DASHSCOPE": "qwen",
}


def strip_json_comments(text: str) -> str:
    """Remove // and /* */ comments from JSONC, preserving // inside strings.

    State machine (not regex) so string contents survive untouched.
    An unterminated block comment raises ValueError: fail closed.
    """
    out: List[str] = []
    index = 0
    length = len(text)
    in_string = False
    escaped = False
    in_line_comment = False
    in_block_comment = False

    while index < length:
        char = text[index]
        nxt = text[index + 1] if index + 1 < length else ""

        if in_line_comment:
            if char == "\n":
                in_line_comment = False
                out.append(char)
            index += 1
            continue

        if in_block_comment:
            if char == "*" and nxt == "/":
                in_block_comment = False
                index += 2
            else:
                index += 1
            continue

        if in_string:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue

        if char == '"':
            in_string = True
            out.append(char)
            index += 1
        elif char == "/" and nxt == "/":
            in_line_comment = True
            index += 2
        elif char == "/" and nxt == "*":
            in_block_comment = True
            index += 2
        else:
            out.append(char)
            index += 1

    if in_block_comment:
        raise ValueError("unterminated block comment")
    return "".join(out)


def parse_opencode_config(text: str) -> List[_core.ModelInfo]:
    """Parse an OpenCode opencode.jsonc (JSONC) into ModelInfo records.

    Entries without a usable ``cost`` block are skipped with a stderr warning
    so one broken entry cannot hide the rest of the provider.
    """
    cleaned = strip_json_comments(text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"opencode config is not valid JSONC: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("opencode config root is not an object")
    # OpenCode V2 writes "providers" (plural); older or hand-written configs
    # may use "provider". Accept both so neither layout yields zero models.
    providers = data.get("providers")
    if providers is None:
        providers = data.get("provider", {})
    if providers is None:
        providers = {}
    if not isinstance(providers, dict):
        raise ValueError("opencode config 'providers' is not an object")

    models: List[_core.ModelInfo] = []
    for provider_name, provider_cfg in providers.items():
        if not isinstance(provider_cfg, dict):
            continue
        entries = provider_cfg.get("models", {})
        if entries is None:
            entries = {}
        if not isinstance(entries, dict):
            continue
        for model_key, cfg in entries.items():
            if not isinstance(cfg, dict):
                continue
            # The config key omits the provider prefix; the full reference is
            # what every harness (and our exporter) needs. Only cost is read —
            # settings.apiKey and every other provider field stay out of the
            # result so a literal key can never reach stdout or a review.
            full_id = f"{provider_name}/{model_key}"
            cost = cfg.get("cost")
            if (
                not isinstance(cost, dict)
                or "input" not in cost
                or "output" not in cost
            ):
                print(f"xrad: skipping {full_id} (missing cost)", file=sys.stderr)
                continue
            try:
                input_per_m = float(cost["input"])
                output_per_m = float(cost["output"])
            except (TypeError, ValueError):
                print(
                    f"xrad: skipping {full_id} (cost is not numeric)",
                    file=sys.stderr,
                )
                continue
            tier = _core.tier_of(input_per_m)
            models.append(
                _core.ModelInfo(
                    id=full_id,
                    provider=str(provider_name),
                    family=_core.family_of(full_id),
                    input_per_m=input_per_m,
                    output_per_m=output_per_m,
                    tier=tier,
                    capability=_core.capability_of(model_key, tier),
                    source="opencode",
                )
            )
    return models


def _model_from_key_name(key: str) -> Optional[_core.ModelInfo]:
    """Map an env var NAME to a ModelInfo. Value is never inspected."""
    upper = key.upper()
    prefix: Optional[str] = None
    for suffix in _KEY_SUFFIXES:
        if upper.endswith(suffix):
            prefix = upper[: -len(suffix)]
            break
    if prefix is None:
        return None
    provider = _PROVIDER_BY_PREFIX.get(prefix, "unknown")
    return _core.ModelInfo(
        id=f"{provider}/detected",
        provider=provider,
        family=provider,
        input_per_m=0.0,
        output_per_m=0.0,
        tier="unknown",
        capability="unknown",
        source="env",
    )


def detect_env(environ: Mapping[str, str]) -> List[_core.ModelInfo]:
    """Detect providers from env var NAMES only. Values are never touched."""
    models: List[_core.ModelInfo] = []
    seen = set()
    for key in environ.keys():  # names only — never environ[key]
        model = _model_from_key_name(key)
        if model is None or model.id in seen:
            continue
        seen.add(model.id)
        models.append(model)
    return models


def parse_claude_settings(text: str) -> List[_core.ModelInfo]:
    """Detect providers declared in a Claude Code settings.json ``env`` block."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"claude settings is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        return []
    env = data.get("env", {})
    if not isinstance(env, dict):
        return []
    return detect_env(env)


def parse_codex_config(text: str) -> List[_core.ModelInfo]:
    """Read the top-level ``model`` key from a Codex config.toml.

    A minimal line parser is used instead of tomllib so Python 3.9 works
    without dependencies. Limitation: '#' inside a quoted value is treated as
    a comment marker; Codex's own keys and typical model ids do not need it.
    """
    model_id: Optional[str] = None
    section = ""
    provider_sections: Dict[str, Dict[str, str]] = {}

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            if section.startswith("model_providers."):
                provider_sections[section.split(".", 1)[1]] = {}
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) > 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if '"' in value or "'" in value:
            # Malformed or triple-quoted: skip rather than export a garbage id.
            continue
        if section == "" and key == "model":
            model_id = value
        elif section.startswith("model_providers."):
            provider_sections[section.split(".", 1)[1]][key] = value

    if not model_id:
        return []

    provider = "codex"
    for name in provider_sections:
        if model_id.startswith(f"{name}/"):
            provider = name
            break

    return [
        _core.ModelInfo(
            id=model_id,
            provider=provider,
            family=_core.family_of(model_id),
            input_per_m=0.0,
            output_per_m=0.0,
            tier="unknown",
            capability="unknown",
            source="codex",
        )
    ]


def detect_harnesses() -> List[str]:
    names = ("opencode", "claude", "codex", "ollama")
    return sorted(name for name in names if shutil.which(name))


def detect(
    paths: Optional[Dict[str, Path]] = None,
    environ: Optional[Mapping[str, str]] = None,
    harnesses: Optional[Sequence[str]] = None,
) -> _core.Detection:
    """Run every detection source. Optional args are test / CLI seams.

    ``paths`` overrides the three config file locations; ``environ`` defaults
    to os.environ; ``harnesses`` defaults to detect_harnesses().
    """
    if paths is None:
        paths = {}
    if environ is None:
        environ = os.environ

    default_paths: Dict[str, Path] = {
        "opencode": Path("~/.config/opencode/opencode.jsonc").expanduser(),
        "claude": Path("~/.claude/settings.json").expanduser(),
        "codex": Path("~/.codex/config.toml").expanduser(),
    }
    parsers = {
        "opencode": parse_opencode_config,
        "claude": parse_claude_settings,
        "codex": parse_codex_config,
    }

    found: List[_core.ModelInfo] = []
    for source, default in default_paths.items():
        path = paths.get(source, default)
        try:
            # utf-8-sig strips a leading BOM when present (common on Windows
            # settings files) and behaves identically to utf-8 otherwise.
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            # A UTF-16 or Latin-1 file must not abort detection of the rest.
            continue
        try:
            found.extend(parsers[source](text))
        except ValueError as exc:
            print(f"xrad: {source} config skipped: {exc}", file=sys.stderr)

    found.extend(detect_env(environ))

    if harnesses is None:
        harnesses = detect_harnesses()
    if "ollama" in harnesses:
        found.append(
            _core.ModelInfo(
                id="ollama/local",
                provider="ollama",
                family="ollama",
                input_per_m=0.0,
                output_per_m=0.0,
                tier="cheap",
                capability="unknown",
                source="ollama",
            )
        )

    # First source wins when the same id is reported twice.
    unique: List[_core.ModelInfo] = []
    seen = set()
    for model in found:
        if model.id in seen:
            continue
        seen.add(model.id)
        unique.append(model)

    return _core.Detection(models=unique, harnesses=sorted(set(harnesses)))


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="detect",
        description="Detect models you can access (configs, env key names, CLIs).",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument(
        "--no-env", action="store_true", help="skip the environment key-name scan"
    )
    parser.add_argument(
        "--no-cli", action="store_true", help="skip installed-CLI detection"
    )
    args = parser.parse_args(argv)

    environ: Mapping[str, str] = {} if args.no_env else os.environ
    detection = detect(
        environ=environ, harnesses=[] if args.no_cli else None
    )

    if args.json:
        payload = {
            "harnesses": detection.harnesses,
            "models": [asdict(model) for model in detection.models],
        }
        print(json.dumps(payload, indent=2))
    else:
        harness_text = (
            ", ".join(detection.harnesses) if detection.harnesses else "(none)"
        )
        print(f"Harnesses: {harness_text}")
        if not detection.models:
            print("Models: none detected")
        for model in detection.models:
            print(
                f"  {model.id:48s} {model.tier:8s} {model.capability:8s} "
                f"${model.input_per_m:.2f}/${model.output_per_m:.2f} per 1M  "
                f"[{model.source}]"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
