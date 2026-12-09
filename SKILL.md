---
name: xrad-agent
description: Configure or audit a multi-model agent harness. Detects the models you can access, scores them by price and capability, assigns PRIMARY / CREATIVE / TECHNICAL / SUPERVISOR / ECO roles with cross-family diversity for review, and exports ready configs for OpenCode, Claude Code, Codex, or generic. Use when asked to set up, review, or cut the cost of a multi-model agent stack, with output caps on review seats.
license: MIT
compatibility: Python 3.9+ for the engine; the skill body alone works on any Agent Skills runtime (OpenCode, Claude Code, Codex).
---

# xrad-agent

You are configuring a portable multi-model harness.

## Policy (always on)

- PRIMARY does 65–80% of tokens; route cheap, mechanical work there.
- Creative rounds go to CREATIVE; intermediate review / hardening rounds to TECHNICAL.
- SUPERVISOR is read-only, ideally a different model family than the implementer, and is invoked once at the end of each review cycle. Budget: at most two supervisor reviews per task — the second exists only to re-check fixes after a REVISION_REQUIRED verdict.
- Delegation packages are compact: requirement, acceptance criteria, relevant files, open questions. Never send unrelated history or secrets.
- ECO never delegates.
- Self-review first; escalate only when it adds something.
- Cap review outputs: reviewer seats ride an output cap (~4,000 tokens) so one rambling round cannot multiply cost; the export applies it where the harness exposes a knob.

## Workflow

1. **Detect.** If `scripts/detect.py` exists, run `python scripts/detect.py --json`. Otherwise scan manually:
   - harness configs: `~/.config/opencode/opencode.jsonc`, `~/.claude/settings.json`, `~/.codex/config.toml`
   - env key *names* (OPENAI_API_KEY, ANTHROPIC_API_KEY, GOOGLE_API_KEY, DEEPSEEK_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, ATLASCLOUD_API_KEY, …). **Report presence only — never print, copy or transmit a key's value.**
   - installed CLIs: `opencode`, `claude`, `codex`, `ollama`
   - or the list the user declared.
2. **Recommend.** Score each model on price tier, capability (tool use, context, reasoning) and family (provider / lineage). Seat one model per role; prefer a different family for SUPERVISOR than for TECHNICAL. If `scripts/recommend.py` exists, run `python scripts/recommend.py --budget <cheap|balanced|quality>` for the deterministic seat table; otherwise derive it yourself from the same criteria. Show the table with the reason for each seat before writing anything.
3. **Confirm.** Ask the user to approve the assignment (and any file edits) before changing configs.
4. **Export.** If `scripts/export.py` exists, run `python scripts/export.py --target <opencode|claude|codex|generic>`. Otherwise write the config yourself from the conventions in `references/exports.md`. The export applies the review-seat output cap where the harness exposes a knob (OpenCode `xrad-audit/` aliases; Codex an honest advisory, since its cap key was dropped) and says so honestly where it does not.

## If the user has no cheap multi-model access

Suggest adding cheap tiers via OpenRouter, Groq, Together, LiteLLM / Ollama, or Atlas Cloud (see `references/promos.md`). One line each, alternatives alongside, with disclosure. Skip entirely when the setup already has cheap multi-model access, and honor `--no-promos`.
