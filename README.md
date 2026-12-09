<div align="center">

# xrad-agent

**Put each model on the job it fits. Keep premium tokens for decisions that need them.**

<p>
  <a href="LICENSE"><img alt="license: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <a href="#install"><img alt="python: 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776AB"></a>
  <a href="#status"><img alt="83 tests passing" src="https://img.shields.io/badge/tests-83-brightgreen"></a>
  <a href="#status"><img alt="dependencies: zero" src="https://img.shields.io/badge/dependencies-zero-555555"></a>
  <a href="#install"><img alt="format: Agent Skill" src="https://img.shields.io/badge/format-Agent%20Skill-8A2BE2"></a>
</p>

<p><a href="README.md"><b>English</b></a> | <a href="README.fa.md">فارسی</a></p>

</div>

<p align="center">
  <img src="docs/images/xrad-flow.png" alt="xrad-agent: token flow and cost per model" width="900">
</p>

> [!IMPORTANT]
> Every review round on a premium model re-bills ~20k instruction tokens and costs **$0.045** before a single finding is written — about nineteen runs of a cheap primary agent.

`xrad` is the Middle Persian word for wisdom (خرد, from Avestan *xratu*). `xrad-agent` is a portable Agent Skill that checks the models already available to you, weighs price against capability, and assigns them to five fixed roles. Cheap models handle routine work; stronger models stay available for decisions that need them.

## Why this exists

This started with a cost, not a paper. I was running a multi-model review loop and the pattern was hard to miss: every round charged the same instruction tokens again, and the rounds kept piling up — a recent plan took ten hardening rounds.

Delegation is where agent costs get out of hand:

- Flagship models grepping files, writing boilerplate, and running tests are doing work that does not need flagship pricing.
- Reviewing your own work with the same model family preserves the same blind spots; reviewing across families catches different failures.
- Review loops multiply, and every round re-bills the instruction tokens.

The answer is not a longer prompt. Decide who does what before the work starts, then save that decision in one file that any Agent Skills runtime can load.

## How it differs from an orchestrator

Most multi-model tools are orchestration frameworks (CrewAI, LangGraph, AutoGen, and similar). They own a runtime and move work between agents through graphs, handoffs, or a scheduler, usually bringing a framework, an SDK, and a new process. `xrad-agent` runs nothing. Your harness already runs the agents; xrad-agent answers a different question: *which model should fill each role, and what will it cost?*

| | **Orchestration frameworks** | **xrad-agent** |
| --- | --- | --- |
| **Runs** | its own runtime + SDK | nothing — your harness |
| **Answers** | how does work flow? | which model plays which role? |
| **Installs as** | a framework, often a new process | a folder any Agent Skills runtime loads |
| **Works with your setup** | replaces or wraps it | fits into it; also composes with an orchestrator |

It composes with orchestration: if you do run a multi-agent workflow, the seats it exports are the roles your orchestrator fills.

## What you can save

Two numbers from this setup make the trade-off concrete: a Kimi-class review round costs **$0.045** before a single finding; a cheap primary-agent run (~24k input tokens) costs **$0.0024**.

For a workload of 12 calls at 25k input / 500 output tokens each, with the same tokens either way:

| Seating | Cost |
| --- | --- |
| All 12 calls on a Kimi-class model ($2 / $10 per M) | ~$0.66 |
| 8 × primary ($0.10 / $0.40) + 2 × technical ($0.15 / $0.50) + 1 × creative ($0.30 / $1.20) + 1 × Kimi supervisor | ~$0.09 |

```mermaid
xychart-beta
    title "Same workload, same tokens"
    x-axis ["All Kimi-class", "xrad mix"]
    y-axis "USD" 0 --> 0.7
    bar [0.66, 0.09]
```

Routing alone is about **86%** cheaper: the token count stays the same, but routine work no longer pays flagship prices. The two-round premium review budget and compact packages reduce token use too — each premium round is ~22k input tokens and $0.045, so ten rounds are ~220k tokens / ~$0.45 against ~44k / ~$0.09 for two. Two premium review rounds cost about what that whole twelve-call mixed workload does.

> [!TIP]
> Just reseating the same workload on cheaper models cuts cost about **86%** — and capping the premium reviews at two costs about what one whole twelve-call workload does.

```mermaid
xychart-beta
    title "Review tokens consumed"
    x-axis ["10 rounds", "2 rounds"]
    y-axis "thousand tokens" 0 --> 250
    bar [220, 44]
```

That split matches this project's own setup: a cheap primary plus Atlas specialists, with prices per million tokens as of Dec 2026 — recheck your provider.

## The five roles

| Role | Job | Token share | Model class |
| --- | --- | --- | --- |
| **PRIMARY** | Runs the workflow and handles the routine work | 65–80% | Cheap, capable |
| **CREATIVE** | Handles art direction and visual / cinematic work | 5–15% | Creative specialist |
| **TECHNICAL** | Handles intermediate review and hardening rounds | 5–15% | Fast technical |
| **SUPERVISOR** | Read-only final review — once, at the end | ~5% | Strong / **different family** |
| **ECO** | Does no delegation at all | — | Same as primary |

## How it works

1. **Detect** — checks harness configs (`opencode.jsonc`, Claude Code settings, Codex `config.toml`), env key *names* (never values), and installed CLIs; or accepts a list you declare.
2. **Recommend** — scores every model by price tier, capability, and family, then assigns one to each role. Cross-family diversity is a first-class criterion for SUPERVISOR.
3. **Export** — writes a per-harness document: an OpenCode JSONC snippet, a Claude Code settings snippet plus `.claude/agents/` frontmatter, Codex config + profile files, or a generic Markdown roster.

## Try it

```bash
python scripts/detect.py --json
python scripts/recommend.py --budget cheap      # cheap | balanced | quality
python scripts/export.py --target opencode      # opencode | claude | codex | generic
```

<details>
<summary>Example: recommend output on one machine</summary>

```text
Role        Model                                  Family         Tier       Token share
------------------------------------------------------------------------------------------------
PRIMARY     atlascloud/xiaomi/mimo-v2.6-pro        mimo           cheap      65-80%
CREATIVE    atlascloud/xiaomi/mimo-v2.6-flash      mimo           cheap      5-15%
TECHNICAL   atlascloud/deepseek-ai/deepseek-v4-flash deepseek       cheap      5-15%
SUPERVISOR  naive/naive-n0.5-flash                 naive          cheap      3-7%
ECO         atlascloud/xiaomi/mimo-v2.6-pro        mimo           cheap      0-0%

Models detected: 96 across families: atlascloud, deepseek, doubao, ergo, gemini, glm, gpt, grok, hy3, hy4, kimi, longcat, mimo, naive, qwen3.5, qwen3.6, qwen3.7, qwen3.8, unknown
```

Model ids differ per machine; `detect` lists what yours has.

</details>

## Install

Drop the `xrad-agent` folder into any of these locations (skill id is `xrad-agent`):

```text
OpenCode    ~/.config/opencode/skills/xrad-agent/SKILL.md
Claude Code ~/.claude/skills/xrad-agent/SKILL.md
Codex       ~/.agents/skills/xrad-agent/SKILL.md
```

The skill body is self-contained and works without the engine. `scripts/` adds a deterministic, zero-LLM path; see Try it.

## Choosing cheaper models

If your setup only exposes expensive models, an aggregator is the quickest way to add cheaper tiers: DeepSeek-, GLM-, and Kimi-class models, plus open-weights behind your own gateway.

- [Atlas Cloud](https://www.atlascloud.ai?ref=XE67Q5) — low per-token rates on the models above (referral link: the maintainer may earn a commission; your price does not change)
- [OpenRouter](https://openrouter.ai) — one key, many providers
- [Groq](https://groq.com) · [Together](https://www.together.ai) — fast, cheap open-weights
- [LiteLLM](https://litellm.ai) / [Ollama](https://ollama.com) — route to your own or local models

No suggestion appears when your setup already has cheap multi-model access; `--no-promos` disables it entirely.

## Status

Tests: **83 passing** (`python -m unittest discover -s tests`), Python 3.9+ standard library only. The skill body and the zero-dependency Python engine (`detect` / `recommend` / `export`) are implemented and tested.

## Links

- Maintainer: [DiegoJr](https://linktr.ee/DiegoJr)

## License

MIT
