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
