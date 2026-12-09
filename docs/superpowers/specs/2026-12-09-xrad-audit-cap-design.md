# Design: capped audit seats

Date: 2026-12-09
Status: approved by the maintainer («go ahead yourself», 2026-12-09); approach 3 below.

## Intent

Bound the output tokens of the three review seats (CREATIVE, TECHNICAL, SUPERVISOR) so a rambling review round cannot multiply cost. Same lever the maintainer's own harness adopted today: model aliases carrying a 4,000-token output ceiling, wired to the reviewer agents.

## Goals

- OpenCode export emits an `xrad-audit/<base-key>` alias per seated review model and points the three review agents at `provider/xrad-audit/<base-key>`.
- Codex review profiles carry an honest advisory comment: no output-cap config exists, because support for `max_output_tokens` was dropped (openai/codex#4138, Nov 2025; maintainer: "we don't plan to add it back").
- Claude Code and generic exports state the honest status instead of emitting config that cannot work: Claude Code exposes no per-agent output cap, and `CLAUDE_CODE_MAX_OUTPUT_TOKENS` is global and not applied to subagent requests (anthropics/claude-code#25569).
- SKILL.md policy line, `references/exports.md` convention, both READMEs (EN/FA, number parity), tests.

## Non-goals

- No change to detect, recommend, scoring, or `ModelInfo`: the alias carries `modelID` + `name` + `limit` + `cost` (opencode.ai/docs/config, Providers example). The live probe of 2026-12-09 showed `cost` does not inherit from the base model, so it is copied explicitly; capabilities and context are unnecessary for a review seat.
- PRIMARY and ECO stay uncapped; the translator seat is untouched.
- No pricing, variant, or provider changes.

## Approaches considered

1. **Extend detect and copy base capabilities into full aliases** — rejected: live probing showed the alias only needs `modelID` + `name` + `limit` + `cost`; capabilities and context are not required, and widening the change into `_core` and detect tests would buy nothing.
2. **Cap in the agent entry** (`request.body` on agents) — rejected: OpenCode V2 does not send agent body fields with model requests, so the cap would be dead config.
3. **Per-target emission with honest fallbacks (chosen)** — OpenCode gets real alias config, Codex gets an honest advisory (it has no cap knob at all), Claude/generic get an advisory. Each target reflects what its harness actually supports.

## Decisions

- Cap: 4,000 output tokens; capped seats live in the `xrad-audit/` namespace.
- Cost is copied explicitly into the alias from the seat's own prices (live probe 2026-12-09: an alias without `cost` reports $0 for its calls, so inherited pricing does not hold).
- Variant suffixes are setup-dependent, not an alias property: a minimal-shape alias in a project config under `--standalone` rejected `#high` with `provider.no-route` (probe 2026-12-09), while the full-spec `-audit` aliases in this machine's global config accept `#high` (every technical/supervisor dispatch uses one). The exporter emits the minimal shape; verify a reasoning variant on the target setup before relying on it.
- Alias key: `xrad-audit/<base-key>`; `modelID`: `<base-key>`; agent model: `<provider>/xrad-audit/<base-key>`; `cost` copied from the seat's own prices.
- Every base, including vendor `*-audit` names and arbitrary pre-existing `xrad-audit/*` ids, gets a fresh `xrad-audit/<base-key>` alias whose `modelID` is the complete original base key and whose `limit.output` is 4000. The namespace is a naming convention, never proof that an existing cap is enforced, so nothing is reused on the strength of a prefix. `tool` and `tool-audit` therefore always resolve to distinct aliases.
- Seats whose model is only an access hint keep today's behavior (they are not exportable anyway).
- Merge note: the OpenCode snippet now also carries a `providers` fragment; the header comment tells the user to merge it under their provider's `models`, not replace the provider.

## Session transfer

The maintainer's other session (`ses_daaabc4c8ffegLAp9z6vlPZEQA`) already receives these caps whenever it runs the shared technical / supervisor / creative subagents — those agent files and the `-audit` aliases are global. What remained was the product update in this repo.

## Left to the builder

Implementation plan at `docs/superpowers/plans/2026-12-09-xrad-audit-cap.md`. Acceptance: unit tests for all four export targets, full suite green, EN/FA README parity, lint clean, commit + push to main.
