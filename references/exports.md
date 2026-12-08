# Export conventions (engine-less fallback)

Use these shapes when `scripts/export.py` is unavailable. PRIMARY is always
the default model; ECO shares PRIMARY.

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
      "description": "Read-only final review of completed work."
    }
  }
}
```

Agents are defined under `agents` (plural). A custom agent defaults to
`mode: "primary"`, so always set `mode: "subagent"` — otherwise SUPERVISOR
becomes a primary-capable agent, contradicting its read-only role.

## Claude Code

PRIMARY: add `"model": "<id>"` to `~/.claude/settings.json`.

Each other role: create `~/.claude/agents/<role>.md` with frontmatter:

```yaml
---
name: <role>
model: <id>
---
```

Then add that role's instructions under the frontmatter. ECO's instructions
must say never delegate.

## Codex CLI (0.134.0+)

PRIMARY: `model = "<id>"` in `~/.codex/config.toml`.

Each other role: a separate `~/.codex/<role>.config.toml` containing only:

```toml
model = "<id>"
```

Launch with `codex --profile <role>`. Since 0.134.0, `[profiles.*]` tables
inside config.toml are rejected as legacy; do not emit them.

## Generic

A Markdown roster: role, model id, family, token share. Works anywhere.
