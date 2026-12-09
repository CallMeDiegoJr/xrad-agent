# xrad-agent README — native & clean redesign

Date: 2026-12-09 · Status: awaiting approval · Scope: `README.md` + `README.fa.md` only (documentation change; no product code)

## Intent

Make the repository landing page attractive and immediately legible using only GitHub's sanitizer-safe toolbox, so a first-time visitor gets in seconds: what this is, why it exists, how it differs from orchestration frameworks, and what it saves.

## Goals

- Strong first impression: centered hero, badges, one headline callout.
- Scannable: a comparison table replaces the prose for the orchestrator question; the two existing charts stay.
- Honest: every existing number, date, caveat and the referral disclosure is kept; no new claims.
- Bilingual parity: same structure in EN and FA; Persian keeps RTL-safe line starts, Persian digits and the colloquial register.

## Non-goals

- No new image assets (no logo PNG, no screenshots, no light/dark image pairs).
- No change to `SKILL.md`, `scripts/` or any behavior.
- The referral section stays visible, contextual and disclosed; prices and dates do not move.

## Approaches considered

- **A — native & clean (picked):** badges, centered hero, callouts, one comparison table, CLI demo — all via sanitizer-safe HTML / Markdown / Mermaid.
- **B — visual heavy:** plus a logo PNG, styled terminal screenshots, light/dark image pairs. More striking, but every asset becomes something to maintain and date.
- **C — content-first:** restructure the narrative (lead bullets, jump links, details-heavy). Better readability, weaker visual design.

A was chosen in the visual companion: it delivers the visual lift with zero asset maintenance, adapts to light/dark automatically, and matches the project's minimal, text-first character.

## What changes (both READMEs, mirrored)

1. **Hero** — a centered block: `xrad-agent` title, tagline, one badges row (shields.io: MIT · Python 3.9+ · tests · zero deps · Agent Skill format), and the plain-text language tabs inside it.
2. **Flow PNG** — stays under the hero, unchanged.
3. **Headline callout** — `> [!IMPORTANT]` with the measured $0.045 review round / nineteen cheap runs fact.
4. **Why this exists** — tightened prose; the same three causes (flagship on routine work, same-family blind spots, multiplying review loops).
5. **xrad vs orchestration frameworks** — new 4-row comparison table (Runs / Answers / Installs as / Works with your setup), plus one closing sentence: it composes with orchestration.
6. **What you can save** — the existing tables and two Mermaid charts stay; add a `> [!TIP]` callout anchoring the ~86% routing saving and the "two premium rounds ≈ the whole twelve-call workload" fact.
7. **Try it (new)** — the three CLI commands, with a real `recommend` output example captured during implementation inside `<details>`, labeled as an example that differs per machine.
8. **Install / cheaper models / status / links / license** — kept and lightly tightened; the referral stays where it is, contextual and disclosed.

## Constraints

- GitHub's README sanitizer allows no `style`, `class`, scripts or custom fonts in the HTML; only `div align`, `dir`, `img`, `a`, `table` and their attributes survive. (The companion mockups used inline styles freely — those styles do **not** go into the README.)
- Persian: every prose line starts with a Persian character, Persian digits in prose, ZWNJ throughout, no machine-Persian tells.
- Verification: `POST /markdown` render probe, RTL checker, Persian lint, unittest suite (the bilingual parity test gains the new markers: badge row, comparison table, callout, details demo), and an eyeball of both rendered pages.

## Left to the builder

Exact shields URLs and alt text, exact comparison-table wording, callout phrasing, and the `<details>` example content — all inside the lines above.
