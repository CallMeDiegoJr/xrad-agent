# xrad-agent

<div align="center">
  <table>
    <tr>
      <td align="center" width="160"><a href="README.md"><b>🇬🇧 English</b></a></td>
      <td align="center" width="160"><a href="README.fa.md">🇮🇷 فارسی</a></td>
    </tr>
  </table>
</div>

<p align="center">
  <img src="docs/images/xrad-flow.png" alt="xrad-agent: token flow and cost per model" width="900">
</p>

**The wise agent.** Seat your models in the roles they're best at — and hold the line on cost.

`xrad` is the Middle Persian word for wisdom (خرد, from Avestan *xratu*). `xrad-agent` is a portable Agent Skill that scans the models you already have access to, scores them by price and capability, and assigns them to five fixed roles — so cheap models do routine work and strong models are reserved for the decisions that need them.

## Why

Delegation is where agent bills explode:

- A review round on a premium model re-bills ~20k+ instruction tokens on every cold call — we measured **$0.045 per round** on a Kimi-class model before a single finding was written.
- Flagship models grepping files, writing boilerplate and running tests is money spent on the wrong work.
- Reviewing your own work with the same model family shares the same blind spots; reviewing across families catches more.

xrad-agent encodes the policy that fixes this, in one folder any Agent Skills runtime can load.

## The five roles

| Role | Job | Token share | Model class |
| --- | --- | --- | --- |
| **PRIMARY** | Orchestrates; does the work | 65–80% | Cheap, capable |
| **CREATIVE** | Art direction, visual / cinematic work | 5–15% | Creative specialist |
| **TECHNICAL** | Intermediate review + hardening rounds | 5–15% | Fast technical |
| **SUPERVISOR** | Read-only final review — once, at the end | ~5% | Strong / **different family** |
| **ECO** | No delegation at all | — | Same as primary |

## How it works

1. **Detect** — scans harness configs (`opencode.jsonc`, Claude Code settings, Codex `config.toml`), env key *names* (never values), and installed CLIs; or takes a list you declare.
2. **Recommend** — scores every model on price tier, capability and family, then seats one per role. Cross-family diversity is a first-class criterion for SUPERVISOR.
3. **Export** — writes a per-harness document: an OpenCode JSONC snippet, a Claude Code settings snippet plus `.claude/agents/` frontmatter, Codex config + profile files, or a generic Markdown roster.

## Install

Drop the `xrad-agent` folder into any of these (skill id is `xrad-agent`):

```text
OpenCode    ~/.config/opencode/skills/xrad-agent/SKILL.md
Claude Code ~/.claude/skills/xrad-agent/SKILL.md
Codex       ~/.agents/skills/xrad-agent/SKILL.md
```

The skill body is self-contained and works without the engine. `scripts/` adds a deterministic, zero-LLM path:

```bash
python scripts/detect.py --json
python scripts/recommend.py --budget cheap      # cheap | balanced | quality
python scripts/export.py --target opencode      # opencode | claude | codex | generic
```

## Choosing cheaper models

If your setup only exposes expensive models, an aggregator is the fastest way to add cheap tiers (DeepSeek-, GLM- and Kimi-class models, plus open-weights behind your own gateway):

- [Atlas Cloud](https://www.atlascloud.ai?ref=XE67Q5) — low per-token rates on the models above (referral link: the maintainer may earn a commission; your price does not change)
- [OpenRouter](https://openrouter.ai) — one key, many providers
- [Groq](https://groq.com) · [Together](https://www.together.ai) — fast, cheap open-weights
- [LiteLLM](https://litellm.ai) / [Ollama](https://ollama.com) — route to your own or local models

No suggestion is shown when your setup already has cheap multi-model access; `--no-promos` disables it entirely.

## Status

The skill body and the zero-dependency Python engine (`detect` / `recommend` / `export`) are implemented and tested: **80 passing** (`python -m unittest discover -s tests`), Python 3.9+ standard library only.

## Links

- Maintainer: [linktr.ee/DiegoJr](https://linktr.ee/DiegoJr)

## License

MIT
