# xrad-agent — Design

## Intent

Portable multi-model cost discipline for AI coding harnesses. One folder tells an agent which of your models to seat in which role — cheap models for routine work, strong models (ideally a different family) for the single end-of-task review — and writes the config for whatever harness you run.

## Why

Agent costs are dominated by the wrong work: flagship models doing mechanical edits, and every delegation / review round charging ~20k+ instruction tokens at premium rates. Role assignment plus a hard review budget cuts most of that without touching quality.

## Goals

- One installable folder (Agent Skills standard) that works on OpenCode, Claude Code and Codex, and degrades gracefully elsewhere.
- Detect models from harness configs, env key names and CLIs — or accept a user-declared list.
- Recommend role assignments with a transparent score: price tier × capability × family diversity.
- Export ready config for each supported harness plus a generic fallback.
- Zero dependencies: Python 3.9+ stdlib only; the skill body alone must remain usable without the engine.

## Non-goals / anti-goals

- Not an orchestrator runtime, gateway or proxy — no requests pass through it.
- Not a benchmark suite; recommendations are rules + prices, not leaderboards.
- No vendor lock-in; no bundled credentials; never read or transmit secret values.
- No per-harness plugin layer in v1 (the skill is the product; plugins can wrap it later).

## Approaches considered

1. **Pure prompt skill** — portable, but detection and scoring vary by model mood. Kept as the fallback path inside the chosen design.
2. **Skill + zero-dependency Python engine** (chosen) — deterministic detect / recommend / export; engine optional; skill still works without it.
3. **Plugin per harness** — best integration, but three codebases and immediate maintenance cost. Deferred until adoption justifies it.

## Decisions

- **Name / slug:** `xrad-agent` (GitHub `CallMeDiegoJr/xrad-agent`, skill id `xrad-agent`). `xrad` = Middle Persian for wisdom (خرد ← Avestan *xratu*); `agent` = English hook. All `xrad-*` slugs measured at 0 collisions; bare `xrad` is noisy (radio/radar substring + a PyPI claim-store package).
- **Roles:** PRIMARY / CREATIVE / TECHNICAL / SUPERVISOR / ECO, with token-share targets and a ≤2 supervisor-review budget.
- **Referral policy (locked):** Atlas Cloud suggested only when the user lacks cheap multi-model access, alongside 2–3 alternatives, with explicit disclosure, `--no-promos`, and a README affiliate section. Referral link live: `https://www.atlascloud.ai?ref=XE67Q5`.
- **Diagrams:** Hero poster (`docs/images/xrad-hero.png`, supplied by the maintainer) at the top of both READMEs; the earlier SVG flow variants and the PNG flow diagram were removed from the repo at the maintainer's request.
- **License:** MIT.
- **Engine shape:** three stdlib-only commands (`detect`, `recommend`, `export`) plus a small shared scorer module; `unittest`, no pytest.
- **Review output caps:** the exporter seats review roles behind a 4,000-token output cap in an `xrad-audit/` alias namespace on OpenCode; Codex, Claude Code and generic get honest advisories (Codex dropped its cap key: openai/codex#4138). Design: docs/superpowers/specs/2026-12-09-xrad-audit-cap-design.md.

## Left to the builder

Implementation plan lives at `docs/superpowers/plans/2026-12-08-xrad-agent.md`; open items: engine + tests (v0.1), published skill catalog listing, measured before/after cost report.
