<div align="center">

# xrad-agent

**Put each model on the job it's best at; save the stronger models for important decisions.**

<p>
  <a href="LICENSE"><img alt="license: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <a href="#install"><img alt="python: 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776AB"></a>
  <a href="#status"><img alt="94 tests passing" src="https://img.shields.io/badge/tests-94-brightgreen"></a>
  <a href="#status"><img alt="dependencies: zero" src="https://img.shields.io/badge/dependencies-zero-555555"></a>
  <a href="#install"><img alt="format: Agent Skill" src="https://img.shields.io/badge/format-Agent%20Skill-8A2BE2"></a>
</p>

<p><a href="README.md"><b>English</b></a> | <a href="README.fa.md">فارسی</a></p>

</div>

<div align="center">
  <img src="docs/images/xrad-hero.png" alt="xrad-agent: same tokens, smarter choices - up to 86% lower cost" width="900">
</div>

> [!IMPORTANT]
> Every review round on a strong model burns about 20k instruction tokens and costs **$0.045** before a single issue is found — about nineteen runs of a cheap primary agent.

`xrad` means *wisdom* in Middle Persian (خرد), from Avestan *xratu*. The skill finds the models you already have access to, checks what each one costs, and gives each a role. Cheap models take the everyday work; stronger models stay free for jobs that actually need them.

## Why I built this

I built this after looking at what last month cost. I was running a loop where models reviewed each other, and every round paid for the same instruction tokens again. The rounds kept stacking up; one recent plan took ten review rounds.

Three things send agent costs through the roof:

- A flagship model grepping files and writing boilerplate pays flagship prices for simple work.
- Review your own work with a model from the same family and the same issues can slip past both. Different families usually catch different things.
- Every review round adds cost, because the instruction tokens get counted again.

A longer prompt won't fix it. Decide what each model should do before the work starts, write that split into a file, and let your agent runtime read that file.

## How it differs from orchestration tools

Tools like CrewAI, LangGraph, and AutoGen manage the flow of work between agents themselves — with graphs, handoffs, or scheduling. Using one usually means adopting a framework, an SDK, and a new process.

`xrad-agent` runs nothing; your current environment already runs the agents. It only helps answer one question: **which role should each model have, and what does it cost?**

| | **Orchestration tools** | **`xrad-agent`** |
| --- | --- | --- |
| **Runs** | its own runtime and an SDK | nothing; it uses your current environment |
| **Answers** | how should work move between agents? | which job should each model do? |
| **Installs as** | usually a new framework and process | a folder that Agent Skills-compatible runtimes read |
| **Works with your setup** | may replace them or wrap around them | works with your current setup and can sit alongside an orchestrator |

It composes with orchestration: run a multi-agent workflow and hand xrad-agent's suggested roles to your orchestrator.

## What you can save

Two numbers from the maintainer's own setup: a review round on a Kimi-class model costs **$0.045** before a single issue is reported. A cheap primary run with about 24k input tokens costs **$0.0024**.

Say you have 12 requests, each using 25k input tokens and 500 output tokens. Token counts are the same either way:

| Seating | Cost |
| --- | ---: |
| All 12 requests on a Kimi-class model | about $0.66 |
| 8 with PRIMARY, 2 with TECHNICAL, 1 with CREATIVE, and 1 SUPERVISOR from the Kimi family | about $0.09 |

Handing routine work to cheaper models cuts cost by about **86%**. The token count doesn't change — you just stop paying flagship prices for simple tasks.

Reviews have their own budget. Each premium review round uses about 22k input tokens and costs $0.045, so ten rounds come to about 220k tokens and $0.45. Two rounds come to about 44k tokens and $0.09. Those two rounds cost about the same as all 12 mixed requests combined.

> [!TIP]
> Move everyday work to cheaper models and cost drops about **86%**. Cap premium reviews at two rounds and the total lands around what one run of those 12 requests costs.

This project uses one cheap primary model plus several Atlas specialist models. Prices are per million tokens and date to December 2026. Check your own provider's pricing before relying on these numbers.

## The five roles

| Role | What it does | Approximate token share | Which model fits |
| --- | --- | ---: | --- |
| **PRIMARY** | Does the main work and everyday tasks | 65–80% | Cheap and capable |
| **CREATIVE** | Ideation and visual or cinematic work | 5–15% | Creative model |
| **TECHNICAL** | Technical review and intermediate fixes | 5–15% | Fast technical model |
| **SUPERVISOR** | One read-only final review at the end | about 5% | Strong model, ideally a different family |
| **ECO** | Works without calling other models | none | Same as PRIMARY |

## How it works

1. **Detect** — reads the config files for OpenCode, Claude Code, and Codex. It sees the names of key-related environment variables but never their values. It also finds installed command-line tools. You can type in a model list yourself.
2. **Recommend** — scores models on price, capability, and family, then proposes a model for each role. For SUPERVISOR, a different family is better.
3. **Export** — builds a config file for your environment: a JSONC snippet for OpenCode, settings plus agent files for Claude Code, profile files for Codex, or a plain Markdown list.

## Capped review seats

Every review round pays for the same instruction tokens again, and a model that rambles burns output tokens going nowhere. The exporter caps the three review seats:

- **OpenCode**: emits `xrad-audit/` aliases (`modelID` plus `limit: {"output": 4000}`) and points creative, technical, and supervisor at them. A vendor model already named `*-audit` still gets its own capped alias, so `tool` and `tool-audit` can never collide.
- **Codex**: has no output-cap config (support was dropped, openai/codex#4138), so each review profile carries an advisory and the cap lives in short, structured prompts.
- **Claude Code and generic**: Claude Code has no per-agent output knob; the generic roster states the cap as a reminder that applies where your harness allows, and the cap lives in short, structured prompts.

The cap applies only to review seats; PRIMARY and ECO stay uncapped. A cap is a ceiling, not a target - it only matters when a review starts to run away.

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

Drop the `xrad-agent` folder into one of these (skill id is `xrad-agent`):

```text
OpenCode    ~/.config/opencode/skills/xrad-agent/SKILL.md
Claude Code ~/.claude/skills/xrad-agent/SKILL.md
Codex       ~/.agents/skills/xrad-agent/SKILL.md
```

The skill text stands on its own — no engine required. The `scripts/` folder does the same jobs with a deterministic, no-LLM path; see Try it.

## Where to get cheaper models

If you only have access to expensive models, an aggregator is a fast way to reach cheaper tiers: DeepSeek-, GLM-, and Kimi-class models, or open-source models you run behind your own gateway.

- **[Atlas Cloud](https://www.atlascloud.ai?ref=XE67Q5):** lower prices on the models above. This is a referral link and the maintainer may earn a commission from it; your price doesn't change.
- **[OpenRouter](https://openrouter.ai):** connect to different providers with one key.
- **[LiteLLM](https://litellm.ai) and [Ollama](https://ollama.com):** send requests to your own models or local models.

If you already have access to several cheap models, no service suggestions appear. `--no-promos` turns off all of them.

## Status

Tests: **94 passing** (`python -m unittest discover -s tests`). The tool needs Python 3.9 or newer and uses only Python's own standard library — no extra dependencies. The skill text and the Python tools for detecting models, proposing roles, and building output are ready and tested.

## Links

- Maintainer: [DiegoJr](https://linktr.ee/DiegoJr)

## License

MIT
