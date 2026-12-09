<div align="center">

# xrad-agent

**Put each model on the job it fits. Save the premium tokens for decisions.**

<p>
  <a href="LICENSE"><img alt="license: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <a href="#install"><img alt="python: 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776AB"></a>
  <a href="#status"><img alt="92 tests passing" src="https://img.shields.io/badge/tests-92-brightgreen"></a>
  <a href="#status"><img alt="dependencies: zero" src="https://img.shields.io/badge/dependencies-zero-555555"></a>
  <a href="#install"><img alt="format: Agent Skill" src="https://img.shields.io/badge/format-Agent%20Skill-8A2BE2"></a>
</p>

<p><a href="README.md"><b>English</b></a> | <a href="README.fa.md">فارسی</a></p>

</div>

<div align="center">
  <img src="docs/images/xrad-hero.png" alt="xrad-agent: same tokens, smarter choices - up to 86% lower cost" width="900">
</div>

> [!IMPORTANT]
> Every review round on a premium model charges ~20k instruction tokens and costs **$0.045** before a single finding is written. That's about nineteen runs of a cheap primary agent.

`xrad` means wisdom in Middle Persian (خرد, from Avestan *xratu*). The skill looks at the models you already have, checks what each one costs, and drops them into five jobs. Cheap models take the everyday work. The strong ones stay free for calls that need them.

## Why I built this

I built this after looking at what the last month cost. I was running a loop where models reviewed each other, and every round was paying for the same instruction tokens again. The rounds kept stacking up. One recent plan took ten hardening rounds.

Three things send agent costs through the roof:

- A flagship model grepping files and writing boilerplate pays flagship prices for dumb work.
- Review your own work with the same model family and you keep the same blind spots. Different families miss different things.
- Review loops multiply. Every round pays for the instruction tokens again.

A longer prompt won't fix it. Decide who does what before the work starts, write it down in one file, and let whatever runs your agents load it.

## How it differs from an orchestrator

Most multi-model tools are orchestration frameworks: CrewAI, LangGraph, AutoGen, and the rest. They own a runtime and pass work between agents with graphs, handoffs, or a scheduler. That usually means a framework, an SDK, and a new process.

`xrad-agent` runs nothing. Your harness already runs the agents. It answers a different question: which model takes which role, and what does it cost?

| | **Orchestration frameworks** | **xrad-agent** |
| --- | --- | --- |
| **Runs** | its own runtime + SDK | nothing — your harness |
| **Answers** | how does work flow? | which model plays which role? |
| **Installs as** | a framework, often a new process | a folder any Agent Skills runtime loads |
| **Works with your setup** | replaces or wraps it | fits into it; also composes with an orchestrator |

It composes with orchestration: run a multi-agent workflow and the seats this exports are the roles your orchestrator fills.

## What you can save

Two numbers from my own setup. A review round on a Kimi-class model costs **$0.045** before a single finding. A cheap primary run with ~24k input tokens costs **$0.0024**.

Twelve calls, 25k in and 500 out each, same tokens either way:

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

Just moving the same workload onto cheaper models comes out about **86%** cheaper. Token count doesn't change. Routine work just stops paying flagship prices.

The review budget does the other half. Each premium round is ~22k input tokens and $0.045, so ten rounds are ~220k tokens / ~$0.45. Two rounds are ~44k / ~$0.09. Those two rounds cost about what the whole twelve-call mixed workload does.

> [!TIP]
> Reseat the same work on cheaper models and cost drops about **86%**. Cap the premium reviews at two and you've spent about what one twelve-call workload costs.

```mermaid
xychart-beta
    title "Review tokens consumed"
    x-axis ["10 rounds", "2 rounds"]
    y-axis "thousand tokens" 0 --> 250
    bar [220, 44]
```

That's the split this project runs: a cheap primary plus Atlas specialists, priced per million tokens as of Dec 2026. Check your own provider before trusting the numbers.

## The five roles

| Role | Job | Token share | Model class |
| --- | --- | --- | --- |
| **PRIMARY** | Runs the workflow and handles the routine work | 65–80% | Cheap, capable |
| **CREATIVE** | Art direction and visual / cinematic work | 5–15% | Creative specialist |
| **TECHNICAL** | Intermediate review and hardening rounds | 5–15% | Fast technical |
| **SUPERVISOR** | Read-only final review, once at the end | ~5% | Strong / **different family** |
| **ECO** | No delegation at all | — | Same as primary |

## How it works

1. **Detect** — checks harness configs (`opencode.jsonc`, Claude Code settings, Codex `config.toml`), env key *names* (never values), and installed CLIs. Or takes a list you type in.
2. **Recommend** — scores every model on price, capability, and family, then fills each role. Cross-family diversity matters most for SUPERVISOR.
3. **Export** — writes one document per harness: an OpenCode JSONC snippet, a Claude Code settings snippet plus `.claude/agents/` frontmatter, Codex config and profile files, or a plain Markdown roster.

## Capped review seats

Every review round pays for the same instruction tokens again, and a model that rambles pays output rates while going nowhere. The exporter caps the three review seats:

- **OpenCode**: emits `-audit` aliases (`modelID` + `limit: {"output": 4000}`) and points creative, technical and supervisor at them.
- **Codex**: each review profile gets `model_max_output_tokens = 4000`.
- **Claude Code / generic**: no per-agent output knob exists, so the export states that plainly and the cap lives in short, structured prompts.

PRIMARY and ECO stay uncapped. The cap is a ceiling, not a target: it only matters when a review starts to run away.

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

Drop the `xrad-agent` folder in one of these (skill id is `xrad-agent`):

```text
OpenCode    ~/.config/opencode/skills/xrad-agent/SKILL.md
Claude Code ~/.claude/skills/xrad-agent/SKILL.md
Codex       ~/.agents/skills/xrad-agent/SKILL.md
```

The skill body stands on its own, no engine needed. `scripts/` is the same thing as a deterministic, zero-LLM path; see Try it.

## Choosing cheaper models

If your setup only has expensive models, an aggregator is the fastest way to add cheaper tiers: DeepSeek-, GLM-, and Kimi-class models, plus open-weights behind your own gateway.

- [Atlas Cloud](https://www.atlascloud.ai?ref=XE67Q5) — low per-token rates on the models above (referral link: the maintainer may earn a commission; your price does not change)
- [OpenRouter](https://openrouter.ai) — one key, many providers
- [LiteLLM](https://litellm.ai) / [Ollama](https://ollama.com) — route to your own or local models

No suggestion shows up if your setup already has cheap multi-model access. `--no-promos` disables it entirely.

## Status

Tests: **92 passing** (`python -m unittest discover -s tests`), Python 3.9+ standard library only. The skill body and the zero-dependency Python engine (`detect` / `recommend` / `export`) are built and tested.

## Links

- Maintainer: [DiegoJr](https://linktr.ee/DiegoJr)

## License

MIT
