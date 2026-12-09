# Capped Audit Seats (output limits for review models) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Execution note (Shahram's ratified policy, same as the 2026-12-09 cost-optimization plan): Naive implements every task in-session; GLM runs one technical review at the end; the supervisor runs once, last, for final review. The two sub-skills above are not used unless Shahram asks.

**Goal:** Ship the maintainer's audit-output-cap mechanism as an xrad-agent product update: the exporter emits capped `-audit` seats for review roles where the harness supports them, and the skill and docs teach the same rule.

**Architecture:** `scripts/export.py` gains a per-target cap layer. OpenCode emits `modelID` + `name` + `limit: {"output": 4000}` alias entries under `providers` and points the three review agents at them; Codex review profiles get `model_max_output_tokens = 4000`; Claude Code and generic get an honest advisory because neither harness exposes a per-agent output cap. No change to detect, recommend, scoring or `ModelInfo`: the documented OpenCode alias needs only `modelID` + `name` + `limit`, inheriting the rest from the base model.

**Tech Stack:** Python 3.9+ standard library only (`unittest`, `json`; `tomllib` in tests when Python 3.11+), the repo's JSONC stripper for parsing exports, Markdown docs.

**Spec:** `docs/superpowers/specs/2026-12-09-xrad-audit-cap-design.md`

## Global Constraints

- Zero dependencies: Python 3.9+ standard library only.
- Cap value: exactly 4000 output tokens; suffix exactly `-audit`.
- PRIMARY, ECO and the translator seat stay uncapped; detect, recommend, scoring and `ModelInfo` are untouched.
- No credentials, no provider/pricing/variant changes; synthetic hints never become loadable ids.
- Both READMEs stay in EN/FA parity: same numbers in both languages; Persian digits in `README.fa.md`; every Persian prose line starts with a Persian character; no plural first person in either language.
- Test runner: `python -m unittest discover -s tests` from the repo root. README test-count claims are pinned to the live suite count by `tests/test_integration.py`, so every new test requires updating all count claims and both badge values.

## Review Focus

1. An alias whose base key already ends in `-audit` must never self-reference (`modelID` equal to its own key) - test in Task 1.
2. Alias keys must preserve slash-containing tails (`atlascloud/deepseek-ai/deepseek-v4.1-flash` becomes `deepseek-ai/deepseek-v4.1-flash-audit`) - test in Task 1.
3. The docs' minimal alias shape (`modelID` + `name` + `limit` only, no capabilities/cost) must resolve and enforce the cap against the live gateway - empirical probe in Task 1, which removes the throwaway alias afterwards.
4. Codex profile caps must not break TOML validity and must not touch the supervisor's `sandbox_mode` - tests in Task 2.
5. EN/FA README parity and the test-count claims must match the real suite after new tests land - Task 5 runs the suite, then updates every claim and badge.

---

### Task 1: OpenCode capped audit aliases

**Files:**
- Modify: `scripts/export.py` (module constants near line 25; `export_opencode` at lines 139-179; new helper next to it)
- Test: `tests/test_export.py`

**Interfaces:**
- Consumes: `_core.ModelInfo` whose `id` is `<provider>/<base-key>`, `_REVIEW_ROLES`, `_exportable`, the existing `make_assignment()` test fixture.
- Produces: module constants `_AUDIT_SUFFIX = "-audit"` and `_AUDIT_OUTPUT_CAP = 4000`; helper `_audit_alias(model: _core.ModelInfo) -> Tuple[str, str, Optional[Dict[str, object]]]` returning `(alias_key, agent_model_ref, alias_entry)`, where `alias_entry` is `None` when the base key already ends in `-audit` (reused as-is, never re-aliased). `export_opencode(assignment)` returns a document whose parsed JSON carries `providers[<provider>].models[<alias_key>]` entries and points `agents[<role>].model` at the capped ref.

- [ ] **Step 1: Write the failing tests**

Add class `TestAuditCapOpencode` to `tests/test_export.py` (import `dataclasses` if not present):

```python
class TestAuditCapOpencode(unittest.TestCase):
    def test_review_agents_point_at_capped_aliases(self):
        parsed = json.loads(
            _detect.strip_json_comments(_export.export_opencode(make_assignment()))
        )
        for role in ("creative", "technical", "supervisor"):
            ref = parsed["agents"][role]["model"]
            self.assertTrue(ref.endswith("-audit"), ref)
            prov, _, key = ref.partition("/")
            entry = parsed["providers"][prov]["models"][key]
            self.assertEqual(entry["modelID"], key[: -len("-audit")])
            self.assertEqual(entry["limit"]["output"], 4000)
            self.assertIn("audit", entry["name"])

    def test_slash_tail_preserved(self):
        base = dataclasses.replace(
            mk("atlascloud/deepseek-ai/deepseek-v4.1-flash", "deepseek"),
            provider="atlascloud",
        )
        parsed = json.loads(
            _detect.strip_json_comments(
                _export.export_opencode(
                    {"PRIMARY": base, "TECHNICAL": base, "ECO": base}
                )
            )
        )
        alias = parsed["providers"]["atlascloud"]["models"][
            "deepseek-ai/deepseek-v4.1-flash-audit"
        ]
        self.assertEqual(alias["modelID"], "deepseek-ai/deepseek-v4.1-flash")
        self.assertEqual(
            parsed["agents"]["technical"]["model"],
            "atlascloud/deepseek-ai/deepseek-v4.1-flash-audit",
        )

    def test_already_audit_base_never_self_aliases(self):
        base = mk("prov/tool-audit", "prov")
        parsed = json.loads(
            _detect.strip_json_comments(
                _export.export_opencode(
                    {"PRIMARY": base, "TECHNICAL": base, "ECO": base}
                )
            )
        )
        self.assertEqual(parsed["agents"]["technical"]["model"], "prov/tool-audit")
        for models in parsed.get("providers", {}).values():
            for key, entry in models.get("models", {}).items():
                self.assertNotEqual(entry.get("modelID"), key, key)

    def test_header_tells_user_to_merge_providers_fragment(self):
        text = _export.export_opencode(make_assignment())
        header = text.split("{", 1)[0].lower()
        self.assertIn("merge", header)
        self.assertIn("do not replace", header)
```

- [ ] **Step 2: Run the tests and confirm they fail**

```powershell
python -m unittest tests.test_export.TestAuditCapOpencode -v
```

Expected: FAIL (no `providers` key in the exported JSON, assertions on `-audit` refs fail).

- [ ] **Step 3: Implement the alias layer in `scripts/export.py`**

Add the two module constants and `_audit_alias` as specified in Interfaces. Then rewrite the agent loop in `export_opencode` so that each seated review role gets `entry["model"] = agent_model_ref` from `_audit_alias`, and every non-`None` alias entry is collected into `body["providers"][model.provider]["models"][alias_key]` (omit `providers` entirely when there are no alias entries). Extend the header comment list with: `// merge the `providers` fragment under your provider's existing `models`;` and `// do not replace the provider block.`. PRIMARY, ECO, the supervisor `permissions` block and `_require_primary` behavior stay exactly as they are.

- [ ] **Step 4: Run the export tests**

```powershell
python -m unittest tests.test_export -v
```

Expected: PASS, including the pre-existing export tests (the parsed `model`, `agents` and `permissions` assertions must all still hold).

- [ ] **Step 5: Prove the minimal alias shape against the live gateway**

Add one throwaway entry to the live `C:\Users\Shahram\.config\opencode\opencode.jsonc` under `providers.atlascloud.models`, exactly in the shape the exporter emits (no capabilities, no cost):

```jsonc
"zai-org/glm-5.3-flash-mincap": {
  "modelID": "zai-org/glm-5.3-flash",
  "name": "GLM mincap probe (test only)",
  "limit": { "output": 4000 }
}
```

Then:

```powershell
$cli = "C:\Users\Shahram\AppData\Roaming\ai.opencode.desktop\cli\2.4.6-x64\opencode-cli.exe"
# resolve + inherited pricing (no variant - isolates the alias shape)
& $cli run --archived --model "atlascloud/zai-org/glm-5.3-flash-mincap" --format json "Reply with exactly: OK"
# cap enforcement
& $cli run --archived --model "atlascloud/zai-org/glm-5.3-flash-mincap" --format json "List exactly 400 numbered items about software testing. Each item must be a complete sentence." | Out-File "$env:TEMP\mincap-probe.jsonl"
Get-Content "$env:TEMP\mincap-probe.jsonl" | Select-Object -Last 1
# variant compatibility (users may add #high by hand)
& $cli run --archived --model "atlascloud/zai-org/glm-5.3-flash-mincap#high" --format json "Reply with exactly: OK"
```

Expected: first run exit 0 with `step_finish` cost > 0 (prices inherited from the base); probe exit 0 with `tokens.output` <= 4000 and `reason: "length"`; the `#high` run either succeeds (no further action) or documents the variant gap, in which case add one caveat line to `references/exports.md` in Task 4. Remove the throwaway alias afterwards, confirm `ConvertFrom-Json` still parses the live config, and confirm zero `mincap` matches remain. Expected cost of this step: under $0.01 (billable chat, no Atlas approval gate).

- [ ] **Step 6: Commit**

```bash
git add scripts/export.py tests/test_export.py
git commit -m "feat(export): emit 4k-capped -audit aliases for OpenCode review seats"
```

### Task 2: Codex review-profile output caps

**Files:**
- Modify: `scripts/export.py` (`export_codex` at lines 252-291)
- Test: `tests/test_export.py`

**Interfaces:**
- Consumes: `_AUDIT_OUTPUT_CAP` and `_AUDIT_SUFFIX` from Task 1; the existing `split_codex_files` test helper.
- Produces: every review profile block in `export_codex` contains `model_max_output_tokens = 4000` plus a comment naming `openai/codex#4138`; the base `~/.codex/config.toml` block stays free of the key; supervisor `sandbox_mode = "read-only"` is unchanged.

- [ ] **Step 1: Write the failing tests**

```python
class TestAuditCapCodex(unittest.TestCase):
    def test_review_profiles_carry_output_cap(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest("tomllib requires Python 3.11+")
        files = split_codex_files(_export.export_codex(make_assignment()))
        for role in ("creative", "technical", "supervisor"):
            parsed = tomllib.loads(files[f"~/.codex/{role}.config.toml"])
            self.assertEqual(parsed["model_max_output_tokens"], 4000)
        base = tomllib.loads(files["~/.codex/config.toml"])
        self.assertNotIn("model_max_output_tokens", base)

    def test_cap_comment_names_known_issue(self):
        self.assertIn("codex#4138", _export.export_codex(make_assignment()))
```

- [ ] **Step 2: Run and confirm failure**

```powershell
python -m unittest tests.test_export.TestAuditCapCodex -v
```

Expected: FAIL (key missing; comment missing).

- [ ] **Step 3: Implement in `export_codex`**

Inside the `_REVIEW_ROLES` loop, after the existing `model = ...` line (and after the supervisor `sandbox_mode` line where present), append two comment lines naming `openai/codex#4138` as the known issue where `model_max_output_tokens` may be ignored, then `model_max_output_tokens = {_AUDIT_OUTPUT_CAP}`. Do not touch the base config block or any other key.

- [ ] **Step 4: Run and confirm pass**

```powershell
python -m unittest tests.test_export -v
```

Expected: PASS, including the existing `test_every_block_is_valid_toml` and `test_supervisor_profile_read_only` tests.

- [ ] **Step 5: Commit**

```bash
git add scripts/export.py tests/test_export.py
git commit -m "feat(export): cap Codex review profiles at 4000 output tokens"
```

### Task 3: Claude Code and generic honest advisories

**Files:**
- Modify: `scripts/export.py` (`export_claude` at lines 207-249; `export_generic` at lines 294-316)
- Test: `tests/test_export.py`

**Interfaces:**
- Consumes: `_AUDIT_OUTPUT_CAP` from Task 1.
- Produces: helper `_claude_cap_note() -> List[str]` (four markdown lines, no config-shaped text); `export_claude` includes it after the PRIMARY settings snippet; `export_generic` ends with a one-line blockquote reminder carrying the exact value of `_AUDIT_OUTPUT_CAP`.

- [ ] **Step 1: Write the failing tests**

```python
class TestAuditCapClaudeGeneric(unittest.TestCase):
    def test_claude_advises_instead_of_faking_a_cap(self):
        text = _export.export_claude(make_assignment())
        self.assertIn("no per-agent output cap", text)
        self.assertIn("claude-code#25569", text)
        self.assertNotIn("maxOutputTokens:", text)
        self.assertNotIn('"max_tokens"', text)

    def test_generic_ends_with_cap_reminder(self):
        text = _export.export_generic(make_assignment())
        self.assertIn("4000", text)
        self.assertTrue(text.rstrip().endswith("allows."), text[-80:])
```

- [ ] **Step 2: Run and confirm failure**

```powershell
python -m unittest tests.test_export.TestAuditCapClaudeGeneric -v
```

Expected: FAIL.

- [ ] **Step 3: Implement `_claude_cap_note` and the two insertions**

The note states: Claude Code exposes no per-agent output cap; `CLAUDE_CODE_MAX_OUTPUT_TOKENS` is global and is not applied to subagent requests (anthropics/claude-code#25569); keep review prompts short and structured; do not emit a per-agent max-tokens field. Insert it after the PRIMARY settings snippet block in `export_claude`. Append to `export_generic`: a blank line and `> Review seats: cap output at {_AUDIT_OUTPUT_CAP} tokens where your harness allows.`

- [ ] **Step 4: Run and confirm pass**

```powershell
python -m unittest tests.test_export -v
```

Expected: PASS, including the existing Claude and generic tests.

- [ ] **Step 5: Commit**

```bash
git add scripts/export.py tests/test_export.py
git commit -m "feat(export): state honest per-harness output-cap status on Claude and generic"
```

### Task 4: Skill policy and export conventions

**Files:**
- Modify: `SKILL.md`
- Modify: `references/exports.md`
- Test: `tests/test_integration.py`

**Interfaces:**
- Consumes: the shapes and values emitted by Tasks 1-3 (documented verbatim in the new conventions section).
- Produces: `SKILL.md` carries a review-cap policy bullet, a sentence in Export step 4, and the phrase `output caps` in the frontmatter description; `references/exports.md` gains section `## Output caps on review seats` documenting the OpenCode alias, the Codex key and the Claude/generic advisory; a new integration test pins both files.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_integration.py`:

```python
class TestSkillPolicy(unittest.TestCase):
    def test_skill_caps_review_outputs(self):
        skill = (REPO / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("output cap", skill)
        conventions = (REPO / "references" / "exports.md").read_text(encoding="utf-8")
        self.assertIn("Output caps on review seats", conventions)
        self.assertIn("model_max_output_tokens", conventions)
        self.assertIn("-audit", conventions)
```

- [ ] **Step 2: Run and confirm failure**

```powershell
python -m unittest tests.test_integration.TestSkillPolicy -v
```

Expected: FAIL (strings absent).

- [ ] **Step 3: Update the skill and the conventions doc**

`SKILL.md`: append `with output caps on review seats` to the frontmatter description; add policy bullet `- Cap review outputs: reviewer seats ride an output cap (~4k tokens) so one rambling round cannot multiply cost; export applies it where the harness exposes a knob.`; add to Export step 4 that the export applies per-harness review-seat caps (OpenCode alias, Codex profile key, honest advisory elsewhere). `references/exports.md`: add the `## Output caps on review seats` section with (a) the OpenCode JSONC alias fragment and the merge instruction, (b) `model_max_output_tokens = 4000` per Codex profile plus the `openai/codex#4138` caveat, (c) the Claude/generic advisory wording, and (d) if Task 1 Step 5 showed the `#high` variant gap on minimal aliases, the one-line caveat about adding reasoning controls.

- [ ] **Step 4: Run and confirm pass**

```powershell
python -m unittest tests.test_integration.TestSkillPolicy -v
python -m unittest discover -s tests
```

Expected: both PASS; the full suite now reports the new total (record it for Task 5).

- [ ] **Step 5: Commit**

```bash
git add SKILL.md references/exports.md tests/test_integration.py
git commit -m "docs: teach review-output caps in the skill and export conventions"
```

### Task 5: READMEs, badge counts and design record

**Files:**
- Modify: `README.md`, `README.fa.md`, `docs/design.md`
- Test: `tests/test_integration.py` (`TestReadmeNativeDesign` marker tuples)

**Interfaces:**
- Consumes: the exact per-target behavior from Tasks 1-3; the suite count from Task 4.
- Produces: section `## Capped review seats` in `README.md`; section `## صندلی‌های بازبینِ سقف‌دار` in `README.fa.md`; every test-count claim and both badge values in both READMEs equal to the live suite count; a design-decision line in `docs/design.md`.

- [ ] **Step 1: Pin the new sections with failing tests**

Add `'## Capped review seats'`, `'model_max_output_tokens'` and `'-audit'` to the marker tuple in `test_en_layout`; add `'## صندلی‌های بازبینِ سقف‌دار'`, `'model_max_output_tokens'` and `سقف` to the marker tuple in `test_fa_layout`.

- [ ] **Step 2: Run and confirm failure**

```powershell
python -m unittest tests.test_integration.TestReadmeNativeDesign -v
```

Expected: FAIL on the new markers.

- [ ] **Step 3: Write the two sections and the design line**

`README.md`, between `## How it works` and `## Try it`:

````markdown
## Capped review seats

Every review round pays for the same instruction tokens again, and a model that rambles pays output rates while going nowhere. The exporter caps the three review seats:

- **OpenCode**: emits `-audit` aliases (`modelID` + `limit: {"output": 4000}`) and points creative, technical and supervisor at them.
- **Codex**: each review profile gets `model_max_output_tokens = 4000`.
- **Claude Code / generic**: no per-agent output knob exists, so the export states that plainly and the cap lives in short, structured prompts.

PRIMARY and ECO stay uncapped. The cap is a ceiling, not a target: it only matters when a review starts to run away.
````

`README.fa.md`, same position (every prose line must start with a Persian character; no plural first person; Persian digits; no em dash):

````markdown
## صندلی‌های بازبینِ سقف‌دار

هر دورِ بازبینی همان توکن‌های دستوری را دوباره حساب می‌کند و مدلی که پراکنده حرف می‌زند، به‌جایِ یافتنِ ایراد، توکنِ خروجی می‌سوزاند. خروجیِ `export` برایِ این سه صندلی سقف می‌زند:

- برایِ **OpenCode**، یک aliasِ `-audit` می‌سازد (`modelID` به‌همراهِ `limit: {"output": 4000}`) و ایجنت‌های creative و technical و supervisor را به آن وصل می‌کند.
- برایِ **Codex**، هر پروفایلِ بازبین `model_max_output_tokens = 4000` می‌گیرد.
- برایِ **Claude Code** و **generic**، سقفِ per-agent وجود ندارد؛ پس خروجی همین را صادقانه می‌نویسد و سقف در پرامپت‌های کوتاه و ساختاریافته اعمال می‌شود.

PRIMARY و ECO سقف ندارند. سقف، هدف نیست؛ فقط جلویِ دورِ بازبینیِ فراری را می‌گیرد.
````

`docs/design.md`, add to Decisions: `- **Review output caps:** the exporter seats review roles behind a 4,000-token output cap (OpenCode -audit aliases, Codex model_max_output_tokens; honest advisory on Claude/generic). Design: docs/superpowers/specs/2026-12-09-xrad-audit-cap-design.md.`

- [ ] **Step 4: Refresh every test-count claim and badge**

```powershell
python -m unittest discover -s tests | Select-String -Pattern "Ran (\d+) tests"
```

Then replace the old count with that exact number in all four files' claims and badges (EN badge alt + badge URL + `N passing` line; FA badge alt + badge URL + `N تست` line). Grep each README to confirm no stale count remains.

- [ ] **Step 5: Run the full suite and the parity gates**

```powershell
python -m unittest discover -s tests
```

Expected: PASS. The suite itself enforces count parity, EN/FA markers, Persian prose-start, Persian anchors and the brand rule.

- [ ] **Step 6: Commit**

```bash
git add README.md README.fa.md docs/design.md tests/test_integration.py
git commit -m "docs: add capped-review-seats section to both READMEs"
```

### Task 6: Final gates - suite, technical review, supervisor, push

**Files:**
- Read-only review inputs: the full diff (`git diff HEAD~5..HEAD`), the spec, this plan.
- Modify only if a review requires it, then re-run the affected checks.

**Interfaces:**
- Consumes: five green commits from Tasks 1-5.
- Produces: an approved, pushed `main`; the final report.

- [ ] **Step 1: Whole-branch validation**

```powershell
python -m unittest discover -s tests
python scripts/detect.py --help; python scripts/recommend.py --help; python scripts/export.py --help
git status --short
```

Expected: all exit 0; working tree clean.

- [ ] **Step 2: Build the review package**

Write the branch diff plus the spec and plan paths to a file, scan it for secret patterns, and confirm zero matches.

- [ ] **Step 3: GLM technical review**

Dispatch the `technical` subagent with: goal, spec path, plan path, diff path, the Task 1-5 test evidence, and three questions (alias schema and merge safety; per-target cap correctness; regression risk to existing export tests). Apply accepted fixes and re-run the suite.

- [ ] **Step 4: Supervisor final review**

Dispatch the `supervisor` subagent once with: requirement, decisions, diff, test evidence and uncertainties. Wait for the real verdict. If REVISION_REQUIRED, apply fixes and re-run; a second supervisor review is allowed only within the two-review budget.

- [ ] **Step 5: Push and verify**

```bash
git push origin main
gh api repos/CallMeDiegoJr/xrad-agent/commits/main --jq .sha
```

Expected: push succeeds; the remote tip equals the local tip.

- [ ] **Step 6: Report to Shahram**

Persian report: what shipped per target, the suite count before/after, the two review verdicts, the push result, and any open item (variant caveat if it applied; the Codex #4138 caveat always applies).

## Post-review revision (supervisor round 1, 2026-12-09)

Two supervisor Critical issues changed the shipped design; this note keeps the tasks above as written while recording the final behavior:

- **OpenCode aliases moved to an `xrad-audit/` namespace.** Alias key = `xrad-audit/<base-key>`; every base, including vendor `*-audit` names and arbitrary pre-existing `xrad-audit/*` ids, gets a fresh capped alias whose `modelID` is the complete original base key. The `tool` / `tool-audit` pair stays collision-free, and `test_preexisting_namespace_input_gets_fresh_capped_alias` pins the adversarial namespace case (suite count 92 -> 94).
- **Supervisor round 2 (final; budget exhausted):** required that the namespace prefix never be treated as proof of a cap, so the pass-through was removed and every base is wrapped in a fresh alias; applied self-verified, with no supervisor review remaining. The supervisor accepted deferred GLM findings 3-5 as shippable and asked for the Codex test to be renamed, which it was.
- **Codex emits an advisory, not `model_max_output_tokens`.** openai/codex#4138 documents that support for `max_output_tokens` was dropped (PR merged 2025-11-21, reverted 2025-11-24, maintainer: "we've decided to drop support entirely ... don't plan to add it back"). Tests now pin absence of the dead key plus the advisory comment; references, SKILL, both READMEs and design.md were aligned.
