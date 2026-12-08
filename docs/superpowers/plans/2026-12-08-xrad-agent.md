# xrad-agent Implementation Plan

> **Outcome (2026-12-08):** built across commits `fcdacab`..`c7989fb`; 65 tests green and pushed. Deviations from this draft, all caught during execution:
> - OpenCode detection accepts both `providers` (V2, plural) and `provider` keys and emits full provider-qualified ids (`provider/modelkey`); the draft assumed singular `provider` with pre-prefixed keys.
> - `family_of()` lowercases its result — providers spell the same family differently (`DeepSeek` vs `deepseek`), and a case split fakes diversity.
> - `render_table()` uses an ASCII `-` in token-share ranges, not an en dash: legacy Windows consoles render U+2013 as a replacement glyph.
> - Claude Code export is a settings.json snippet for PRIMARY plus `.claude/agents/<role>.md` frontmatter blocks — Claude Code has no single-file agents schema, so the draft's strict-JSON export was wrong.
> - Codex export emits one block per file (`~/.codex/config.toml` + `~/.codex/<role>.config.toml`), never `[profiles.*]` tables: Codex 0.134.0+ rejects those tables as legacy.
> - Test counts grew from the draft's estimates (65 actual vs 33 estimated) as edge cases gained coverage.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the zero-dependency Python engine (detect / recommend / export) for the xrad-agent portable multi-model harness skill.

**Architecture:** Four files in `scripts/` — a shared `_core.py` (dataclasses, pricing tiers, scoring, role seating) plus three stdlib-only CLIs that import it. `detect` scans harness configs, env key *names* and installed CLIs and emits a `Detection`; `recommend` seats models into the five roles by price × capability × cross-family diversity; `export` writes target-harness config. SKILL.md body works without any of it.

**Tech Stack:** Python 3.9+ standard library only (argparse, dataclasses, json, os, pathlib, re, shutil, sys). Tests: `unittest`, no pytest, no pip install.

**Spec:** `docs/design.md` (committed in the repo at `docs/design.md`)

## Global Constraints

- Zero third-party dependencies. `python -c "import ..."` beyond stdlib is a test failure.
- Never read, print, copy or transmit the *value* of any env var whose name is a known API-key name. Presence only.
- All paths are user-relative (`~/.config/opencode/...`, `~/.claude/...`, `~/.codex/...`). No machine-specific paths.
- Skill id `xrad-agent` stays kebab-case 1–64 chars; SKILL.md frontmatter `name` matches it.
- Export output must parse as valid JSON (Claude Code), valid JSON-with-comments tolerated (OpenCode), valid TOML (Codex), or readable Markdown (generic).
- Policy constants (`ROLE_ORDER`, `ROLE_TOKEN_SHARE`, `BUDGETS`) live once in `_core.py` and are imported, never redefined.
- Every CLI must run both as `python scripts/<name>.py` (script, `__package__` falsy) and as `from scripts import <name>` (package, tests). Use the shim at the top of each CLI after stdlib imports:
  ```python
  if __package__:
      from . import _core
  else:
      import _core
  ```
  `export.py` uses the same pattern for `detect` and `recommend`. This is the only sanctioned way to import siblings.

## Review Focus

1. **Malformed / partial harness config** — a `opencode.jsonc` with comments, or a config whose model entry lacks `cost`, must be skipped with a warning to stderr, not crash; exit 0.
2. **Env key-name filtering** — `PATH`, `HOME`, `LANG`, `NODE_PATH` must be ignored; an unknown `*_API_KEY` suffix must still yield a `ModelInfo` with `provider` derived from the suffix and zero prices. Presence only, value never touched.
3. **Under-stocked model pool** — 1–2 available models must yield a valid assignment with `None` for unseatable roles plus a `not enough models` note; no `IndexError`.
4. **Config escaping** — a model id containing `/` or `#` or `"` must not produce broken JSON/TOML in export output.
5. **Cross-family supervisor** — given 4 models of family A (individually higher-scoring) and 1 of family B, SUPERVISOR must seat B whenever TECHNICAL seats an A model, even if A scores higher.

---

### Task 1: Shared scorer — `_core.py`

**Files:**
- Create: `scripts/_core.py`
- Test: `tests/test_core.py`

**Interfaces:**
- Consumes: nothing (first task).
- Produces (imported by Tasks 2–4):
  - `ModelInfo` frozen dataclass: `id: str, provider: str, family: str, input_per_m: float, output_per_m: float, tier: str, capability: str, source: str`
  - `Detection` frozen dataclass: `models: list[ModelInfo], harnesses: list[str]`
  - `ROLE_ORDER = ("PRIMARY", "CREATIVE", "TECHNICAL", "SUPERVISOR", "ECO")`
  - `ROLE_TOKEN_SHARE = {"PRIMARY": (0.65, 0.80), "CREATIVE": (0.05, 0.15), "TECHNICAL": (0.05, 0.15), "SUPERVISOR": (0.03, 0.07), "ECO": (0.0, 0.0)}`
  - `BUDGETS = {"cheap": 0.9, "balanced": 0.6, "quality": 0.3}` — price weight in `score()`; 1 − price weight is capability weight.
  - `family_of(model_id: str) -> str` — first token after a known provider prefix, else first `-`-segment.
  - `tier_of(input_per_m: float) -> str` — `< 0.5` → `"cheap"`, `< 2.0` → `"mid"`, else `"premium"`.
  - `capability_of(model_id: str, tier: str) -> str` — `"strong"` if model id contains `pro`/`max`/`ultra` or tier is `premium`; `"solid"` if tier `mid` or id contains `flash`/`mini`/`lite`; else `"basic"`.
  - `score(model: ModelInfo, budget: str, pool: Sequence[ModelInfo]) -> float` — `w * price_component + (1 − w) * capability_norm`, where `price_norm = (p − min_p) / (max_p − min_p)` over `p = m.input_per_m + m.output_per_m` across `pool` (guard `max_p == min_p` → `price_norm = 0.5`), `price_component = 1 − price_norm`, `capability_norm` maps `basic=0.0/solid=0.6/strong=1.0/unknown=0.5`, `w = BUDGETS[budget]`. Returns `0.0` for unknown `budget`. `pool` is the full candidate list — `seat()` scores once against it and never rescores against a shrinking pool.
  - `seat(models: list[ModelInfo], budget: str) -> dict[str, ModelInfo | None]` — compute `ranked = sorted(models, key=lambda m: score(m, budget, models), reverse=True)` once; PRIMARY = cheapest `capability == "strong"` model with `input_per_m <= median` (fallback: cheapest model of any capability); pop it. CREATIVE = `ranked.pop(0)` (highest-scored remaining); TECHNICAL = `ranked.pop(0)`; SUPERVISOR = first remaining whose `family` differs from TECHNICAL's family, else `ranked.pop(0)`; ECO = PRIMARY. Empty pool → all `None`. `ranked` stays sorted because only its head is removed.
  - `render_json(assignment: dict) -> str` — `json.dumps({role: (m.id if m else None) for ...}, indent=2)`.

- [ ] **Step 1: Create package markers and write the failing tests**

Create empty `scripts/__init__.py` and `tests/__init__.py` (package markers so both `python -m unittest tests.test_core` and `from scripts import _core` resolve), then write `tests/test_core.py` — exact cases:
- `test_family_of`: `family_of("atlascloud/deepseek-ai/deepseek-v4.1-flash") == "deepseek"`; `family_of("gpt-4o") == "gpt"`; `family_of("kimi-k3.1-pro") == "kimi"`.
- `test_tier_boundaries`: `tier_of(0.1) == "cheap"`; `tier_of(1.0) == "mid"`; `tier_of(5.0) == "premium"`; `tier_of(0.5) == "mid"` (boundary inclusive).
- `test_capability_heuristic`: `capability_of("deepseek-v4.1-flash", "mid") == "solid"`; `capability_of("kimi-k3.1-pro", "premium") == "strong"`; `capability_of("llama-3-8b", "cheap") == "basic"`.
- `test_score_ordering`: pool of two models with identical `capability="solid"` — one `input_per_m=0.1`, one `input_per_m=5.0`; `score(cheap, "cheap", pool) > score(expensive, "cheap", pool)`.
- `test_score_unknown_budget`: `score(m, "nope", [m]) == 0.0`.
- `test_score_pool_equal_prices`: `score(m, "balanced", [m, same_price_twin])` has price_component 0.5 — no ZeroDivisionError.
- `test_seat_returns_all_roles`: 4 distinct models → `set(assignment) == set(ROLE_ORDER)`, PRIMARY is ECO, `None` never for a role seated from 4 models.
- `test_seat_empty`: `seat([], "balanced") == {r: None for r in ROLE_ORDER}`.
- `test_seat_understocked`: `seat([one_model], "balanced")` → exactly 3 roles `None` (`CREATIVE`, `TECHNICAL`, `SUPERVISOR`), `PRIMARY` and `ECO` seated, no exception.
- `test_supervisor_cross_family` (Review Focus #5): 4 `family="deepseek"` models (higher output prices) + 1 `family="kimi"` model; `budget="quality"`; assert `assignment["SUPERVISOR"].family == "kimi"` when `assignment["TECHNICAL"].family == "deepseek"`.

- [ ] **Step 2: Run tests, expect import failure**

Run: `python -m unittest tests.test_core -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts._core'` (the package exists from Step 1, the module file does not).

- [ ] **Step 3: Implement `_core.py`**

Exact signatures as in the Interfaces block above. `score()` normalises prices with `(p - min) / (max - min)` guard for `max == min` (return 0.5 price component). `seat()` uses `sorted(models, key=lambda m: score(m, budget), reverse=True)`.

- [ ] **Step 4: Run tests, expect pass**

Run: `python -m unittest tests.test_core -v`
Expected: PASS (10 tests).

- [ ] **Step 5: Commit**

```bash
git add scripts/_core.py scripts/__init__.py tests/__init__.py tests/test_core.py
git commit -m "feat: shared scorer and role seater (_core.py)"
```

---

### Task 2: Detection — `scripts/detect.py`

**Files:**
- Create: `scripts/detect.py`
- Test: `tests/test_detect.py`
- Fixture: `tests/fixtures/opencode.jsonc`, `tests/fixtures/settings.json`, `tests/fixtures/config.toml`

**Interfaces:**
- Consumes: `_core.ModelInfo`, `_core.Detection`, `_core.family_of`, `_core.tier_of`, `_core.capability_of`.
- Produces (imported by Task 3):
  - `detect(paths: dict[str, Path] | None = None) -> Detection` — `paths` maps source name to override file (test seam); omit → `~/.config/opencode/opencode.jsonc`, `~/.claude/settings.json`, `~/.codex/config.toml`.
  - `parse_opencode_config(text: str) -> list[ModelInfo]` — strip `//` and `/* */` comments (state machine, not regex: strings must survive), `json.loads`, walk `provider[*].models[*]` → `ModelInfo(id=<key>, provider=<provider name>, family=family_of(key), input_per_m=<cost.input>, output_per_m=<cost.output>, tier=tier_of(input), capability=capability_of(key, tier), source="opencode")`. Skip entries missing `cost` or `cost.input` — warn to stderr, continue.
  - `parse_claude_settings(text: str) -> list[ModelInfo]` — walk `env` keys matching `*[API_]KEY` / `*_TOKEN` names; provider from suffix map (`ANTHROPIC`→`anthropic`, `OPENAI`→`openai`, `GOOGLE`/`GEMINI`→`google`, `DEEPSEEK`→`deepseek`, `GROQ`→`groq`, `OPENROUTER`→`openrouter`, `ATLASCLOUD`→`atlascloud`, `TOGETHER`→`together`, `MISTRAL`→`mistral`, `XAI`→`xai`, `MOONSHOT`→`moonshot`, `ZHIPUAI`/`ZAI`→`zai`, `QWEN`/`DASHSCOPE`→`qwen`). `ModelInfo(id=f"{provider}/detected", provider=..., family=provider, input_per_m=0.0, output_per_m=0.0, tier="unknown", capability="unknown", source="env")`. Value never read — iterate `keys()` only.
  - `parse_codex_config(text: str) -> list[ModelInfo]` — no tomllib (3.9 target): line parser. Top-level `model = "..."` → one `ModelInfo(id=..., provider="codex", family=family_of(...), source="codex", prices 0.0, tier/capability "unknown"`). `[model_providers.X]` blocks with `name`/`env_key`/`wire_api` → provider hints, merged if the `model` id starts with `X/`.
  - `detect_harnesses() -> list[str]` — `shutil.which` for `("opencode", "claude", "codex", "ollama")`, returns sorted installed names. `ollama` present also appends `ModelInfo(id="ollama/local", provider="ollama", family="ollama", source="ollama", prices 0.0, tier="cheap", capability="unknown")`.
  - `main(argv: list[str] | None = None) -> int` — argparse: `--json` (emit `{"harnesses": [...], "models": [asdict...]}`), `--no-env`, `--no-cli`. Exit 0. Never print any env value.

- [ ] **Step 1: Write fixtures and failing tests**

Fixtures (exact content pinned):
- `tests/fixtures/opencode.jsonc`: JSON with a `//` comment and one `"cost"` block for `atlascloud/deepseek-ai/deepseek-v4.1-flash` (`input: 0.3, output: 1.2`) and one entry *without* `cost`.
- `tests/fixtures/settings.json`: `{"env": {"ANTHROPIC_API_KEY": "x", "PATH": "/usr/bin", "LANG": "C", "UNKNOWN_FOO_API_KEY": "y"}}`.
- `tests/fixtures/config.toml`: top-level `model = "gpt-5.2-codex"` plus `[model_providers.OpenAI]` with `name = "OpenAI"` and `env_key = "OPENAI_API_KEY"`.

`tests/test_detect.py` cases:
- `test_strip_jsonc_comments_preserves_strings`: input `{"u": "http://x//y", "//": "keep"}` → parses; URL not truncated.
- `test_parse_opencode_reads_costs`: `parse_opencode_config(fixture)` → 1 model, `input_per_m == 0.3`, `source == "opencode"`.
- `test_parse_opencode_skips_missing_cost`: no exception; stderr contains `skipping`; model without cost absent.
- `test_parse_env_presence_only`: `parse_claude_settings(fixture)` → providers `{"anthropic", "unknown"}` (suffix `FOO_API_KEY` → provider `"unknown"`); `PATH`/`LANG` absent. Also monkeypatch `os.environ["FAKE_SECRET_API_KEY"]="S3CRET"` and assert the returned `ModelInfo.id` does **not** contain `S3CRET` (Review Focus #2).
- `test_parse_codex_model`: `parse_codex_config(fixture)` → 1 model, `id == "gpt-5.2-codex"`, `source == "codex"`.
- `test_detect_with_overrides`: `detect(paths={...fixture paths...})` returns `Detection` with `len(models) >= 2` and `harnesses` is a list.
- `test_detect_missing_files`: `detect(paths={"opencode": Path("/nonexistent/x")})` → empty models, no crash.

- [ ] **Step 2: Run, expect failure**

Run: `python -m unittest tests.test_detect -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.detect'`.

- [ ] **Step 3: Implement `scripts/detect.py`**

Comment stripper: single-pass state machine over chars, tracking `"in_string"`, `escape`, `in_line_comment`, `in_block_comment`; `"` flips string, `\` escapes inside string, `//` outside string starts line comment, `/*` starts block, `*/` ends it. Keep all other chars. Codex line parser: split on first `=`, strip quotes/whitespace; track current section `[name]`.

- [ ] **Step 4: Run, expect pass**

Run: `python -m unittest tests.test_detect -v`
Expected: PASS (7 tests).

- [ ] **Step 5: Smoke-test CLI on the real machine**

Run: `python scripts/detect.py --json`
Expected: valid JSON, `"harnesses"` includes at least `claude` and `opencode`; models list non-empty; output contains no key-like value (grep the stdout for `sk-`, `gho_`, `anjoman_` → no hits).

- [ ] **Step 6: Commit**

```bash
git add scripts/detect.py tests/test_detect.py tests/fixtures/ tests/__init__.py
git commit -m "feat: detect models from harness configs, env names, CLIs"
```

---

### Task 3: Recommendation — `scripts/recommend.py`

**Files:**
- Create: `scripts/recommend.py`
- Test: `tests/test_recommend.py`

**Interfaces:**
- Consumes: `_core.Detection`, `_core.ModelInfo`, `_core.seat`, `_core.ROLE_TOKEN_SHARE`, `_core.BUDGETS`.
- Produces:
  - `recommend(det: Detection, budget: str = "balanced") -> dict[str, ModelInfo | None]` — delegates to `_core.seat(det.models, budget)`; appends a human note when `len(det.models) < len([r for r in ROLE_ORDER if r != "ECO"])`: return type stays `dict`, note goes to stderr in `render`.
  - `render_table(assignment: dict, det: Detection) -> str` — text table: role | model id | family | tier | token share range. When a model is `None` → `(not seated)`. Final line: `Models detected: N across families: a, b`.
  - `_parse_declared(spec: str) -> ModelInfo` — parses one `family:name:in:out` declared-model spec (source `"declared"`); exported so `export.py` can reuse it instead of duplicating the parser.
  - `main(argv: list[str] | None = None) -> int` — argparse: `--budget {cheap,balanced,quality}` default `balanced`; `--json` → `render_json`; `--models` repeatable `family:name:in:out` declared-model overrides (source `"declared"`). Reads `detect()` when `--models` absent. Exit 0. Unknown budget → stderr warning + exit 2.

- [ ] **Step 1: Write failing tests**

`tests/test_recommend.py`:
- `test_recommend_balances_families`: `Detection(models=[4x deepseek-priced-high, 1x kimi], harnesses=["opencode"])` → `recommend(det, "quality")["SUPERVISOR"].family == "kimi"`.
- `test_recommend_table_includes_share`: `render_table(...)` contains `"65–80%"` for PRIMARY and `"3–7%"` for SUPERVISOR.
- `test_recommend_understocked`: `Detection(models=[1 model], ...)` → `recommend(...)` returns all 5 keys; stderr (via `contextlib.redirect_stderr`) contains `not enough models`.
- `test_recommend_declared`: `main(["--models", "myprov/fam:my-model:0.1:0.2", "--budget", "cheap", "--json"])` → return 0; stdout parses as JSON; `PRIMARY` id contains `my-model`.
- `test_recommend_unknown_budget`: `main(["--budget", "nope"])` → return 2.

- [ ] **Step 2: Run, expect failure**

Run: `python -m unittest tests.test_recommend -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.recommend'`.

- [ ] **Step 3: Implement `scripts/recommend.py`**

Declared-model parser (`_parse_declared`): input `family:name:in:out`; `rsplit(":", 2)` → `(head, in_s, out_s)` so names containing `:` survive; `head.split(":", 1)` → `(family, name)`. Construct `ModelInfo(id=f"{family}/{name}", provider=family, family=family, input_per_m=float(in_s), output_per_m=float(out_s), tier=tier_of(in), capability=capability_of(name, tier), source="declared")`. `main` joins repeated `--models` specs into the declared list and, when non-empty, skips `detect()`.

- [ ] **Step 4: Run, expect pass**

Run: `python -m unittest tests.test_recommend -v`
Expected: PASS (5 tests).

- [ ] **Step 5: Smoke-test**

Run: `python scripts/recommend.py --budget cheap`
Expected: table printed; at least PRIMARY seated; no traceback.

- [ ] **Step 6: Commit**

```bash
git add scripts/recommend.py tests/test_recommend.py
git commit -m "feat: role recommendation with budget and declared models"
```

---

### Task 4: Export — `scripts/export.py`

**Files:**
- Create: `scripts/export.py`
- Test: `tests/test_export.py`

**Interfaces:**
- Consumes: `_core.ROLE_ORDER`, `_core.ModelInfo`, `scripts.recommend.recommend`, `scripts.detect.detect`.
- Produces:
  - `export_opencode(assignment: dict) -> str` — JSONC snippet: `{"agent": {"primary": {"model": "<id>"}}, ...}` mapping roles to lowercase agent keys; model ids placed as JSON string values via `json.dumps` (escaping guaranteed).
  - `export_claude(assignment: dict) -> str` — `{"agents": {"primary": {"model": "<id>"}}, ...}` valid strict JSON; `json.dumps(..., indent=2)`.
  - `export_codex(assignment: dict) -> str` — TOML-ish snippet: `# xrad-agent assignment`, then `model = "<PRIMARY id>"`, `[agents.creative] model = "<id>"` etc. Quoting via a `toml_str` helper: `"` → `\"`, `\` → `\\`, newline → `\n`.
  - `export_generic(assignment: dict) -> str` — Markdown table: role | model id | why (token share).
  - `export(target: str, assignment: dict) -> str` — dispatch; `KeyError` → `ValueError(f"unknown target: {target}")`.
  - `main(argv: list[str] | None = None) -> int` — argparse: `--target {opencode,claude,codex,generic}` required; `--budget`; `--out <path>` (default stdout); `--models` declared overrides. Exit 0; unknown target → stderr + exit 2.

- [ ] **Step 1: Write failing tests**

`tests/test_export.py`:
- `test_export_claude_is_strict_json`: `json.loads(export_claude(a))` succeeds; keys `primary`, `supervisor` present.
- `test_export_opencode_tolerates_jsonc`: strip `//` line comments (reuse `detect.parse_opencode_config`'s stripper) then `json.loads` succeeds.
- `test_export_codex_quoting`: assignment with model id `myprov/f#"x"` → output contains `myprov/f#\"x\"`; parse each `model = "..."` line back and assert round-trip equals original id.
- `test_export_codex_toml_valid`: `tomllib` if available (3.11+) → `tomllib.loads(export_codex(a))` succeeds; else skip test.
- `test_export_generic_contains_share`: output contains `65–80%`.
- `test_export_unknown_target`: `export("nope", a)` raises `ValueError`.
- `test_main_writes_file`: `main(["--target", "generic", "--out", tmp_path, "--models", "p/f:m:0.1:0.2"])` → return 0; file exists; content non-empty.

- [ ] **Step 2: Run, expect failure**

Run: `python -m unittest tests.test_export -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.export'`.

- [ ] **Step 3: Implement `scripts/export.py`**

`toml_str` helper exact behaviour above. `main` builds a `Detection` from `detect()` or declared models (same parser as `recommend.main` — import `_parse_declared` from `scripts.recommend` to avoid duplication), then `recommend(det, budget)`, then `export(...)`.

- [ ] **Step 4: Run, expect pass**

Run: `python -m unittest tests.test_export -v`
Expected: PASS (7 tests).

- [ ] **Step 5: Smoke-test all four targets**

Run, each must exit 0 and print non-empty output:
```
python scripts/export.py --target opencode --models myprov/fam:m:0.1:0.2
python scripts/export.py --target claude   --models myprov/fam:m:0.1:0.2
python scripts/export.py --target codex    --models myprov/fam:m:0.1:0.2
python scripts/export.py --target generic  --models myprov/fam:m:0.1:0.2
```

- [ ] **Step 6: Commit**

```bash
git add scripts/export.py tests/test_export.py
git commit -m "feat: export role assignment to opencode/claude/codex/generic"
```

---

### Task 5: Integration — SKILL.md + README + full suite

**Files:**
- Modify: `SKILL.md` (add `scripts/` command examples already referenced — verify commands match real CLI flags)
- Modify: `README.md` (replace "Preview" status with real test count + install smoke command)
- Test: `tests/test_integration.py`

**Interfaces:**
- Consumes: everything above.
- Produces: a green full-suite run and docs that match the actual CLI.

- [ ] **Step 1: Write failing test**

`tests/test_integration.py`:
- `test_skill_commands_exist`: read `SKILL.md`, extract every `python scripts/<name>.py` token, assert each maps to an existing file in `scripts/`.
- `test_readme_commands_exist`: same for `README.md` fenced bash blocks containing `python scripts/`.
- `test_all_cli_help`: for each of `detect`, `recommend`, `export`: `subprocess.run([sys.executable, path, "--help"])` → returncode 0.
- `test_no_third_party_imports`: walk `scripts/*.py`, assert every `import X` has `X` in stdlib allowlist (parse with `ast`, check `ast.Import`/`ast.ImportFrom` module first segment).

- [ ] **Step 2: Run, expect failure**

Run: `python -m unittest discover -s tests -v`
Expected: FAIL (currently no `test_integration.py` target mismatches yet — expect at least the help smoke to reveal any arg mismatch).

- [ ] **Step 3: Fix SKILL.md / README.md to match real CLIs**

Make docs claim only flags that exist. README "Preview" section → `Tests: N/N pass (unittest, stdlib only); install: python scripts/detect.py --json`.

- [ ] **Step 4: Run full suite**

Run: `python -m unittest discover -s tests -v`
Expected: PASS — every test from Tasks 1–5 green (expected total: 33 tests).

- [ ] **Step 5: Commit**

```bash
git add SKILL.md README.md tests/test_integration.py
git commit -m "test: integration checks — docs match CLI, stdlib-only enforced"
```

- [ ] **Step 6: Push**

```bash
git push origin main
```
