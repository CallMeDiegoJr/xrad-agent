# Native README Redesign — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign both xrad READMEs with an attractive, native GitHub look (centered hero, badge row, callouts, comparison table, real CLI demo) using zero new image assets.

**Architecture:** Documentation-only change. `README.md` and `README.fa.md` are rewritten in mirrored structure; three new integration tests pin the shared markers so neither language drifts. Verification pairs the repo tests with GitHub's own `/markdown` render probe.

**Tech Stack:** Markdown + sanitizer-safe HTML + Mermaid (already used); Python 3.9 stdlib `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-09-xrad-readme-native-design.md`

## Global Constraints

- Images: only the existing `docs/images/xrad-flow.png` and shields.io badge images; no new assets.
- README HTML must be sanitizer-safe: no `style`, `class`, scripts or custom fonts; allowed attributes include `align`, `dir`, `src`, `alt`, `href`, `title`, `colspan`.
- Persian copy: every prose line starts with a Persian character; Persian digits in prose; ZWNJ throughout; colloquial register; no machine-Persian tells.
- Brand: «Xrad» in Persian prose is **خرَد**, never اکس‌راد / اکس راد; identifiers and paths (`xrad-agent`, `xrad-flow.png`, `scripts/*.py`) stay Latin.
- Keep every existing number, date, caveat and the referral disclosure (contextual, disclosed, alternatives shown, `--no-promos` flag); prices and Dec 2026 date do not move.
- Bilingual structure parity: same sections, same markers, same demo in both READMEs.
- Test-count claims: badge alt text `83 tests passing`; EN keeps a bare mention `83 passing` (e.g. `Tests: 83 passing`) and FA keeps `۸۳ تست سبز`, because the existing count test matches that exact shape. The number 83 is the suite total after Task 1; re-capture it if the suite grows.
- No product-code change: `scripts/`, `SKILL.md` and behavior stay untouched.
- Suite must be green at Task 4; Tasks 1–3 may leave targeted tests red.

## Review Focus

1. **Stale suite-count claims** — badge, Status line or any mention drifting from the real suite → `test_en_layout` / `test_fa_layout` assert every count claim equals `suite.countTestCases()` (Task 1).
2. **Phonetic brand leak** — «اکس‌راد» slipping into Persian copy → `test_fa_layout` asserts it is absent and «خرد» present (Task 1).
3. **RTL breakage** — badge rows, tabs or callout prefixes forcing LTR on FA prose lines → `test_fa_prose_starts_with_persian` walks every prose line outside code, HTML and tables (Task 1).
4. **Renderer rejection** — new HTML, alert syntax or Mermaid failing GitHub's sanitizer → live `POST /markdown` probes after each README (Tasks 2–3) plus marker tests.
5. **Fabricated demo** — CLI example output not matching the real tool → Task 2 captures `scripts/recommend.py --budget cheap` output first and pastes it verbatim; tests pin that the `<details>` demo with a `PRIMARY` line exists in both READMEs.

---

### Task 1: Pin the redesign structure in tests (+ repo hygiene)

**Files:**
- Modify: `tests/test_integration.py` (append `TestReadmeNativeDesign`)
- Modify: `.gitignore` (`.superpowers/` already added; confirm)
- Commit: `docs/superpowers/specs/2026-12-09-xrad-readme-native-design.md`, this plan

**Interfaces:**
- Produces: the marker strings and row labels consumed by Task 2 and Task 3.

- [ ] **Step 1: Append the failing tests to `tests/test_integration.py`**

```python
class TestReadmeNativeDesign(unittest.TestCase):
    """Structure of the native, asset-free README redesign (2026-12-09)."""

    def readme(self, name):
        return (REPO / name).read_text(encoding="utf-8")

    def count_claims(self, text):
        hits = re.findall(r"([0-9۰-۹]+)\s*(?:tests?\s+)?passing", text)
        hits += re.findall(r"([0-9۰-۹]+)\s*تست", text)
        table = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
        return [int(hit.translate(table)) for hit in hits]

    def prose_lines(self, text):
        in_fence = False
        for lineno, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if line.startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence or not line:
                continue
            if line.startswith(("<", "![", "|", "<!--")):
                continue
            line = re.sub(r"^>\s*\[![A-Z]+\]\s*", "", line)
            body = line.lstrip("#>*-_` ")
            if body:
                yield lineno, body

    def test_en_layout(self):
        text = self.readme("README.md")
        for marker in (
            'align="center"', 'img.shields.io/badge/', '> [!IMPORTANT]', '> [!TIP]',
            '<details>', 'docs/images/xrad-flow.png', 'atlascloud.ai?ref=XE67Q5',
            'referral', 'python scripts/recommend.py --budget cheap', 'PRIMARY',
        ):
            self.assertIn(marker, text, f"README.md missing {marker!r}")
        for cell in ("Runs", "Answers", "Installs as", "Works with your setup"):
            self.assertIn(f"| **{cell}**", text, f"comparison row {cell!r} missing")
        actual = unittest.defaultTestLoader.discover(str(TESTS)).countTestCases()
        claims = self.count_claims(text)
        self.assertTrue(claims, "README.md states no test count")
        self.assertTrue(all(c == actual for c in claims),
                        f"README.md count claims {claims} != suite {actual}")

    def test_fa_layout(self):
        text = self.readme("README.fa.md")
        for marker in (
            'align="center"', 'img.shields.io/badge/', '> [!IMPORTANT]', '> [!TIP]',
            '<details>', 'docs/images/xrad-flow.png', 'atlascloud.ai?ref=XE67Q5',
            'رفرال', 'python scripts/recommend.py --budget cheap', 'PRIMARY', 'خرد',
        ):
            self.assertIn(marker, text, f"README.fa.md missing {marker!r}")
        for marker in ("اکس‌راد", "اکس راد"):
            self.assertNotIn(marker, text, "Persian prose must say خرد")
        for cell in ("اجرا می‌کنه", "جواب می‌ده", "نصب می‌شه", "با چیدمانِ فعلی"):
            self.assertIn(f"| **{cell}**", text, f"comparison row {cell!r} missing")
        actual = unittest.defaultTestLoader.discover(str(TESTS)).countTestCases()
        claims = self.count_claims(text)
        self.assertTrue(claims, "README.fa.md states no test count")
        self.assertTrue(all(c == actual for c in claims),
                        f"README.fa.md count claims {claims} != suite {actual}")

    def test_fa_prose_starts_with_persian(self):
        for lineno, body in self.prose_lines(self.readme("README.fa.md")):
            self.assertRegex(
                body[0], r"[\u0600-\u06FF]",
                f"README.fa.md:{lineno} must start with a Persian character: {body[:30]!r}",
            )
```

- [ ] **Step 2: Run the new tests and verify they fail**

Run: `python -m unittest tests.test_integration.TestReadmeNativeDesign -v`
Expected: FAIL — `align="center"`, `> [!IMPORTANT]`, row labels and similar markers missing from the current READMEs.

- [ ] **Step 3: Run the full suite and record the new total**

Run: `python -m unittest discover -s tests`
Expected: `Ran 83 tests` (3 new), with the three new `TestReadmeNativeDesign` tests plus the existing `test_readme_test_count_matches` failing (READMEs still claim 80). If the total differs from 83, use the real total as N in Tasks 2–3.

- [ ] **Step 4: Commit**

```bash
git add tests/test_integration.py .gitignore docs/superpowers/specs docs/superpowers/plans
git commit -m "test: pin native README redesign structure (red)"
```

---

### Task 2: Redesign README.md (English)

**Files:**
- Modify: `README.md` (full rewrite of structure; wording kept or tightened)

**Interfaces:**
- Consumes: markers and EN row labels from Task 1 (`Runs`, `Answers`, `Installs as`, `Works with your setup`); N = 83.
- Produces: the structural template that Task 3 mirrors in Persian.

- [ ] **Step 1: Capture the real demo output**

Run: `python scripts/recommend.py --budget cheap`
Save stdout — it becomes the `<details>` example verbatim.

- [ ] **Step 2: Rewrite `README.md` in this order**

1. Centered hero (`<div align="center">`): `# xrad-agent`, tagline, badges row (MIT · Python 3.9+ · `83 tests passing` · zero deps · Agent Skill), language tabs (`English` active | `فارسی`), closing `</div>`.
2. `docs/images/xrad-flow.png` (unchanged, with alt text).
3. `> [!IMPORTANT]` callout carrying the measured `$0.045` review round and the "about nineteen cheap primary runs" comparison.
4. **Why I built this** — tightened to four short paragraphs: the cost story, then the three causes.
5. **How it differs from an orchestrator** — the 4-row comparison table with the pinned row labels, plus one closing sentence on composing with orchestration.
6. **What you can save** — existing tables and two Mermaid charts untouched; add `> [!TIP]` with the ~86% routing saving and the "two premium rounds ≈ the whole twelve-call workload" fact.
7. **Try it** — the three CLI commands; then `<details><summary>Example: recommend output on one machine</summary>` with the captured output in a code fence, and a note that ids differ per machine.
8. **Install / Choosing cheaper models / Status (`Tests: 83 passing`) / Links / License** — kept and lightly tightened; the Atlas referral block stays contextual and disclosed with alternatives and `--no-promos`.

- [ ] **Step 3: Verify EN tests pass**

Run: `python -m unittest tests.test_integration.TestReadmeNativeDesign.test_en_layout -v`
Expected: PASS. (The FA tests stay red until Task 3.)

- [ ] **Step 4: Probe GitHub's renderer**

Render `README.md` with `gh api markdown -F "text=@README.md" -F mode=gfm -F context=CallMeDiegoJr/xrad-agent`.
Expected: 2 `data-type="mermaid"` containers, `div align` survived, no U+FFFD characters.

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs: native hero, badges, alerts and comparison table (EN)"
```

---

### Task 3: Redesign README.fa.md (Persian, flawless)

**Files:**
- Modify: `README.fa.md` (mirror of Task 2)

**Interfaces:**
- Consumes: the structure and demo from Task 2; FA row labels from Task 1; N = 83.

- [ ] **Step 1: Rewrite `README.fa.md` as the Persian mirror**

Same section order and markers as Task 2 with: title `ایجنتِ خردمند (xrad-agent)`; brand mention as خَرد; Persian digits; tabs `فارسی` active | `English`; comparison rows `| **اجرا می‌کنه** |`, `| **جواب می‌ده** |`, `| **نصب می‌شه** |`, `| **با چیدمانِ فعلی** |` and the empty first header cell, `فریم‌ورک‌های ارکستراسیون`, `خرد`; Status `۸۳ تست سبز`; the same demo output; referral text containing `رفرال`.

- [ ] **Step 2: Persian QA pass**

Send the rewritten FA README to the `translator` subagent (GPT-6-Luna) and ask for errors only — mistranslations, calques, wrong polarity, machine-Persian tells, ZWNJ/digit/punctuation slips; apply its findings; re-read every changed line.

- [ ] **Step 3: Verify FA tests pass**

Run: `python -m unittest tests.test_integration.TestReadmeNativeDesign.test_fa_layout tests.test_integration.TestReadmeNativeDesign.test_fa_prose_starts_with_persian -v`
Expected: PASS (brand, markers, counts and every prose line starting Persian).

- [ ] **Step 4: Run the full suite and probe the renderer**

Run: `python -m unittest discover -s tests` → `Ran 83 tests`, OK.
Then `gh api markdown -F "text=@README.fa.md" -F mode=gfm -F context=CallMeDiegoJr/xrad-agent` → 2 mermaid containers, `div align` survived, no U+FFFD.

- [ ] **Step 5: Commit**

```bash
git add README.fa.md
git commit -m "docs: native hero and comparison table, flawless Persian (FA)"
```

---

### Task 4: Final verification and wrap-up

**Files:**
- Modify: `docs/superpowers/specs/2026-12-09-xrad-readme-native-design.md` (status line: implemented)

**Interfaces:**
- Consumes: all prior tasks.

- [ ] **Step 1: Full verification**

- `python -m unittest discover -s tests` → 83 passing, exit 0.
- Render probe both READMEs: 2 mermaid containers each, no U+FFFD.
- `git status -sb` clean and equal to `origin/main`.

- [ ] **Step 2: Content audit**

Skim `git diff` for the redesign: no number, date, caveat or the `--no-promos` note lost; no product code touched; referral still contextual and disclosed.

- [ ] **Step 3: Close the spec and commit**

Set the spec's `Status:` to `implemented`, commit, push.

- [ ] **Step 4: Stop the brainstorming companion server**

Run the companion's `scripts/stop-server.sh` with the session directory under `.superpowers/brainstorm/`, then confirm the background shell ended.
