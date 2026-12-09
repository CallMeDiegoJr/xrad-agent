# Export conventions (engine-less fallback)

Use these shapes when `scripts/export.py` is unavailable. PRIMARY is always
the default model; ECO shares PRIMARY.

## Concrete IDs only

Never write an access hint into a harness config. Entries like
`provider/detected` (from an env key name) or `ollama/local` (from CLI
presence) are not resolvable model IDs. If PRIMARY is only a hint, emit a
diagnostic instead of config, and ask the user to declare models with
`--models FAMILY:NAME:IN:OUT` or add priced models to their harness config.

## Cross-target compatibility

IDs detected from an OpenCode config (`provider/model`) are OpenCode-native.
Claude Code and Codex resolve models through their own registries, so those
IDs may not resolve there. When writing a non-OpenCode target, state this
explicitly at the top of the document and ask the user to re-declare
target-native IDs or verify each one. Declared IDs (`--models`) are assumed
intentional and carry no warning.

## OpenCode — `~/.config/opencode/opencode.jsonc`

```jsonc
{
  "model": "<PRIMARY id>",
  "agents": {
    "creative": {
      "mode": "subagent",
      "model": "<CREATIVE id>",
      "description": "Art direction and visual work."
    },
    "technical": {
      "mode": "subagent",
      "model": "<TECHNICAL id>",
      "description": "Intermediate code review and hardening rounds."
    },
    "supervisor": {
      "mode": "subagent",
      "model": "<SUPERVISOR id>",
      "description": "Read-only final review of completed work; invoked once.",
      "permissions": [
        { "action": "edit", "resource": "*", "effect": "deny" },
        { "action": "shell", "resource": "*", "effect": "deny" }
      ]
    }
  }
}
```

Agents are defined under `agents` (plural). A custom agent defaults to
`mode: "primary"`, so always set `mode: "subagent"`. SUPERVISOR's read-only
policy is enforced by `permissions`, not by prose: deny `edit` and `shell`.

## Claude Code

PRIMARY: add `"model": "<id>"` to `~/.claude/settings.json`.

Each other role is a **complete** agent file at
`~/.claude/agents/<role>.md`. `description` is required for file-based
subagents; instructions go in the file body, not outside the file:

````markdown
## ~/.claude/agents/supervisor.md

```markdown
---
name: supervisor
description: Read-only final review of completed work; invoked once.
model: <SUPERVISOR id>
tools: Read, Grep, Glob, WebFetch, WebSearch
---

You are the SUPERVISOR. Read-only final review, invoked exactly once at
the end. Inspect the deliverable and return a verdict with prioritized
findings. You cannot edit files or run shell commands; the tools field
above enforces this.
```
````

SUPERVISOR gets `tools:` restricted to read-only tools (no Edit/Write/Bash).
ECO's instructions must say never delegate.

## Codex CLI (0.134.0+)

PRIMARY: `model = "<id>"` in `~/.codex/config.toml`.

Each other role: a separate `~/.codex/<role>.config.toml` with top-level
keys, launched via `codex --profile <role>`:

```toml
model = "<SUPERVISOR id>"
sandbox_mode = "read-only"
```

Since 0.134.0, `[profiles.*]` tables inside config.toml are rejected as
legacy; do not emit them. SUPERVISOR's profile sets
`sandbox_mode = "read-only"` so its read-only policy is enforced.

## Generic

A Markdown roster: role, model id, family, token share. Unresolved hints are
shown as `(unresolved hint)`, never as loadable models. This target never
refuses — it is the diagnostic fallback.

## Output caps on review seats

The exporter applies these automatically; the shapes below are what it
writes, and what to hand-write when `scripts/export.py` is unavailable.
Reviews multiply cost: every round re-pays the instruction tokens, and a
model that rambles pays output rates while going nowhere. Cap the three
review seats (CREATIVE, TECHNICAL, SUPERVISOR) where the harness lets you.

### OpenCode

Emit an alias per seated review model and point the agent at it. Capped
seats live in an `xrad-audit/` namespace (`xrad-audit/<base-key>`), so a
vendor model already named `*-audit` still gets a guaranteed cap and two
seats named `tool` and `tool-audit` never collide. The shape is `modelID`
+ `name` + `limit` + `cost`; copy `cost` from the base model because an
alias without `cost` reports $0 for its calls. Every base gets a fresh
alias; a pre-existing `xrad-audit/*` id is never trusted on its name
alone, because the namespace is a naming convention, not proof that a
cap is enforced.

```jsonc
"xrad-audit/deepseek-ai/deepseek-v4.1-flash": {
  "modelID": "deepseek-ai/deepseek-v4.1-flash",
  "name": "xrad-audit/deepseek-ai/deepseek-v4.1-flash (capped review seat)",
  "limit": { "output": 4000 },
  "cost": { "input": 0.3, "output": 1.2 }
}
```

Merge the fragment under the provider's existing `models`; do not replace
the provider block, and keep the provider's existing `options` (`apiKey`,
`baseURL`) intact. The fragment belongs under the provider your seat's
model actually lives in: when detection came from a Codex-only pool, ids
may be bare keys and the exporter may name a provider you do not have, so
re-check the detection source before merging - a provider block with
models but no `options` cannot authenticate. The cap covers completion
**and** reasoning tokens on reasoning models (live check: steps stopped at
exactly 4000 with `reason: "length"`). Variant suffixes are setup-dependent: a `#high`-style
suffix on a minimal alias in a project config under `--standalone` failed
with `provider.no-route`, while the full-spec hand-written `-audit` aliases
in the maintainer's own setup (a different, hand-authored shape) accept
`#high`. Verify a reasoning variant on your
own setup before relying on it.

### Codex

Codex has no working output-cap config: support for the
`model_max_output_tokens` config (`max_output_tokens` on the wire) was
dropped (openai/codex#4138, Nov 2025: a fix was merged, reverted days
later, and the maintainer decided not to accept it back; the key was
removed from the docs). The exporter writes an advisory comment into each
review profile instead of a dead key; keep review prompts short and
structured.

### Claude Code and generic

Claude Code exposes no per-agent output cap: its frontmatter has no
max-output field, and `CLAUDE_CODE_MAX_OUTPUT_TOKENS` is global and not
applied to subagent requests (anthropics/claude-code#25569). State this in
the export instead of emitting dead config. "Generic" is a roster, not a
harness: whether a per-agent cap exists depends on whatever runs it, so
the reminder says "where your harness allows". Keep review prompts short
and structured.
