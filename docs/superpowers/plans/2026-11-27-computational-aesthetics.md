# Computational Aesthetics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a deterministic computational-aesthetics gate so `Grade.Y` requires Safety, Craft, and Aesthetics.

**Architecture:** A new static analyser computes Birkhoff `M = O / max(C, 0.05)`, whitespace balance, and typographic hierarchy from parsed HTML/CSS. `BurhanVerifier` exposes the result as a third independent verdict; CLI and docs report it. Browser measurements may refine type evidence but are never required; screenshot capture is an optional external-VLM hook.

**Tech Stack:** Python 3.10+, stdlib, existing `tawatur.checks.css` parser, pytest, optional Playwright.

**Spec:** `docs/2026-11-27-computational-aesthetics-design.md`

## Global Constraints

- Static-first: no network, API key, VLM call, or Playwright requirement in the core gate.
- Constants are exact: `M_MIN = 0.8`, `M_MAX = 3.0`, `C_MIN = 0.35`, `HIERARCHY_MIN = 2.0`, `WHITESPACE_MIN = 0.08`, `WHITESPACE_MAX = 0.55`.
- Exact sterile finding detail: `Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)`.
- Aesthetic failures are `fail` findings, never `catastrophe`; `Grade.BOT` semantics stay unchanged.
- `Grade.Y` requires `safety.passed and craft.passed and aesthetics.passed`; any failure downgrades an otherwise-`Y` result to `Grade.Z`.
- Keep Safety, Craft, and Aesthetics visibly separate in `VerifyResult`, `summary()`, and CLI JSON.
- Package version becomes `0.3.0`.
- The working directory is not a git repository; task “commit” steps are checkpoints, and any real commit/push requires explicit founder approval.

## Review Focus

- **Safe but sterile page** must be `Z`, not `Y`, and must carry the exact finding — pinned in Task 2, step 1.
- **Rich but safe page** must earn `Y` with all three verdicts true — pinned in Task 2, step 1.
- **CDN-only or commented motion** must not inflate complexity — pinned in Task 1, step 1.
- **Cramped text wall and empty huge box** must both fail the balance checks — pinned in Task 1, step 1.
- **Generated template and minimal fallback** must still earn `Y`; thresholds are not relaxed to force this — pinned in Task 5, step 1.

---

### Task 1: Aesthetics analyser

**Files:**
- Create: `tawatur/checks/aesthetics.py`
- Test: `tests/test_aesthetics.py`

**Interfaces:**
- Consumes: `tawatur.checks.css.parse_stylesheet`, `extract_elements`, `Stylesheet`, `Element`; `tawatur.findings.Finding`, `FindingSet`; `tawatur.checks.slop` motion helpers where reusable.
- Produces: `AestheticsAnalysis` with `order`, `complexity`, `m`, `whitespace_ratio`, `hierarchy_ratio`, `checks`, `findings`, `passed`, and `summary()`; `analyse_aesthetics(html_code: str, browser_measurements=None) -> AestheticsAnalysis`.

- [x] **Step 1: Write the failing tests**

Create `tests/test_aesthetics.py` with these fixtures and tests. Import `DEEP_CRAFT_HTML` from `tests/test_deep_craft.py` as the rich document; it already has semantic regions, inline SVG, canvas, one accent, real motion with a reduced-motion guard, `h1/body > 2`, a modular `h2`, and two font stacks.

```python
STERILE_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Notes</title><style>
*, *::before, *::after { box-sizing: border-box; }
body { margin: 0; color: #111111; background: #ffffff; font-size: 1rem; line-height: 1.6; }
h1 { font-size: 2rem; }
@media (min-width: 40em) { body { padding: 1rem; } }
</style></head><body><h1>Notes</h1><p>One plain note.</p></body></html>
"""

def test_sterile_page_has_low_complexity_and_fails_the_gate():
    analysis = analyse_aesthetics(STERILE_HTML)
    assert analysis.passed is False
    assert analysis.checks["sufficient_complexity"] is False
    assert analysis.complexity < 0.35
    assert analysis.m > 3.0
    assert any(
        f.detail == "Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)"
        for f in analysis.findings
    )

def test_rich_balanced_page_passes_the_gate():
    analysis = analyse_aesthetics(DEEP_CRAFT_HTML)
    assert analysis.passed is True
    assert 0.8 <= analysis.m <= 3.0
    assert analysis.complexity >= 0.35
    assert analysis.hierarchy_ratio >= 2.0
    assert all(analysis.checks.values())

def test_cdn_only_and_commented_motion_do_not_raise_complexity():
    base = STERILE_HTML.replace("</head>", '<script src="https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/gsap.min.js"></script></head>')
    assert analyse_aesthetics(base).checks["sufficient_complexity"] is False
    commented = STERILE_HTML.replace("</style>", "/* @media (prefers-reduced-motion: reduce) { * { animation: none; } } */</style>")
    assert analyse_aesthetics(commented).checks["sufficient_complexity"] is False

def test_cramped_and_empty_pages_fail_balance():
    cramped = STERILE_HTML.replace("One plain note.", "word " * 400)
    empty = STERILE_HTML.replace("One plain note.", "Hi").replace("padding: 1rem;", "padding: 400px;")
    assert analyse_aesthetics(cramped).checks["not_cramped"] is False
    assert analyse_aesthetics(empty).checks["not_empty"] is False
```

- [x] **Step 2: Run the test to verify it fails**

Run: `PYTHONPATH=. pytest -q tests/test_aesthetics.py`
Expected: FAIL with `ModuleNotFoundError: tawatur.checks.aesthetics`.

- [x] **Step 3: Implement `analyse_aesthetics` and `AestheticsAnalysis`**

Implement exact constants from Global Constraints. Compute order, complexity, whitespace, and hierarchy per spec §3. Reuse the CSS parser; strip comments before motion detection. Accept `browser_measurements` and use computed font sizes/families from `viewport_styles` only to refine hierarchy and pairing. Required check keys are exactly: `optimal_m`, `sufficient_complexity`, `not_cramped`, `not_empty`, `strong_hierarchy`, `font_pairing`, `modular_scale`. `passed` is the conjunction of those checks. Emit the exact sterile finding when complexity is below the floor.

- [x] **Step 4: Run the tests to verify they pass**

Run: `PYTHONPATH=. pytest -q tests/test_aesthetics.py`
Expected: PASS.

- [x] **Step 5: Checkpoint**

Record in plan: analyser and five focused tests green. No commit without founder approval.

---

### Task 2: Verifier integration

**Files:**
- Modify: `tawatur/verifier.py`
- Test: `tests/test_aesthetics.py`

**Interfaces:**
- Consumes: `analyse_aesthetics`, `AestheticsAnalysis` from Task 1.
- Produces: `AestheticsVerdict.from_analysis(analysis)`; `VerifyResult.aesthetics`; `VerifyResult.metrics` keys `aesthetic_m`, `aesthetic_order`, `aesthetic_complexity`, `aesthetic_whitespace_ratio`, `aesthetic_hierarchy_ratio`.

- [x] **Step 1: Write the failing tests**

Append to `tests/test_aesthetics.py`:

```python
from tawatur.lattice import Grade
from tawatur.verifier import BurhanVerifier
from conftest import make_essence

def test_sterile_page_is_downgraded_to_z_with_exact_finding():
    result = BurhanVerifier().verify(STERILE_HTML, make_essence())
    assert result.grade is Grade.Z
    assert result.is_catastrophic is False
    assert result.safety.passed is True
    assert result.aesthetics.passed is False
    assert any(
        f.detail == "Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)"
        for f in result.findings
    )

def test_rich_page_earns_y_with_all_three_verdicts():
    result = BurhanVerifier().verify(DEEP_CRAFT_HTML, make_essence())
    assert result.grade is Grade.Y, result.summary()
    assert result.safety.passed is True
    assert result.craft.passed is True
    assert result.aesthetics.passed is True
    assert result.metrics["aesthetic_m"] >= 0.8
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `PYTHONPATH=. pytest -q tests/test_aesthetics.py -k "downgraded or three_verdicts"`
Expected: FAIL with `AttributeError: 'VerifyResult' object has no attribute 'aesthetics'`.

- [x] **Step 3: Integrate the third verdict**

Add `AestheticsVerdict` beside `CraftVerdict`. Call `analyse_aesthetics(ui_code, browser_measurements=measurements)` after browser measurement selection. Add aesthetics findings with severity `fail`. Add a summary line. Change grade logic so `Y` also requires `aesthetics.passed`; reason text is `aesthetics gate failed: <failed checks>`. Do not add aesthetics checks to safety invariants or catastrophe reasons.

- [x] **Step 4: Run the tests to verify they pass**

Run: `PYTHONPATH=. pytest -q tests/test_aesthetics.py`
Expected: PASS.

- [x] **Step 5: Checkpoint**

Record in plan: third verdict integrated; sterile `Z`, rich `Y`, safety still true for sterile page.

---

### Task 3: CLI JSON surface

**Files:**
- Modify: `tawatur/cli.py`
- Test: `tests/test_cli_verify.py`

**Interfaces:**
- Consumes: `VerifyResult.aesthetics` from Task 2.
- Produces: JSON keys under `payload["aesthetics"]`: `passed`, `m`, `order`, `complexity`, `whitespace_ratio`, `hierarchy_ratio`, `checks`.

- [x] **Step 1: Write the failing test**

Append to `tests/test_cli_verify.py`, using the existing `_write` helper and `clean_html`:

```python
def test_verify_json_exposes_aesthetics(tmp_path, capsys, clean_html):
    path = _write(tmp_path, clean_html)
    code = main(["verify", str(path), "--prompt", PROMPT, "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert set(payload["aesthetics"]) == {
        "passed", "m", "order", "complexity", "whitespace_ratio", "hierarchy_ratio", "checks"
    }
```

- [x] **Step 2: Run the test to verify it fails**

Run: `PYTHONPATH=. pytest -q tests/test_cli_verify.py::test_verify_json_exposes_aesthetics`
Expected: FAIL with `KeyError: 'aesthetics'`.

- [x] **Step 3: Add the JSON object**

In `_verify_to_json`, emit the seven keys above from `result.aesthetics` and `result.metrics`.

- [x] **Step 4: Run the test to verify it passes**

Run: `PYTHONPATH=. pytest -q tests/test_cli_verify.py`
Expected: PASS.

- [x] **Step 5: Checkpoint**

Record in plan: CLI reports all three verdicts.

---

### Task 4: Screenshot hook

**Files:**
- Modify: `tawatur/checks/browser.py`
- Test: `tests/test_browser_screenshot.py`

**Interfaces:**
- Consumes: `BrowserUnavailable`, `playwright_available`, `BrowserVerifier`.
- Produces: `BrowserVerifier.capture_screenshot(html_code: str, out_path) -> str`.

- [x] **Step 1: Write the failing tests**

```python
from pathlib import Path
import pytest
from tawatur.checks import browser as browser_mod
from tawatur.checks.browser import BrowserUnavailable, BrowserVerifier

def test_capture_screenshot_degrades_without_playwright(monkeypatch, tmp_path):
    monkeypatch.setattr(browser_mod, "playwright_available", lambda: False)
    with pytest.raises(BrowserUnavailable):
        BrowserVerifier().capture_screenshot("<html></html>", tmp_path / "shot.png")

def test_capture_screenshot_returns_path_and_creates_parent(monkeypatch, tmp_path):
    class FakePage:
        def set_content(self, html, wait_until):
            assert html == "<html></html>"
            assert wait_until == "load"
        def screenshot(self, path, full_page):
            assert full_page is True
            Path(path).write_bytes(b"png")
    class FakeBrowser:
        def new_page(self):
            return FakePage()
        def close(self):
            pass
    class FakePlaywright:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def chromium(self):
            return type("Launcher", (), {"launch": lambda self, **kw: FakeBrowser()})()
    monkeypatch.setattr(browser_mod, "playwright_available", lambda: True)
    monkeypatch.setattr(browser_mod, "sync_playwright", lambda: FakePlaywright(), raising=False)
    out = tmp_path / "nested" / "shot.png"
    assert BrowserVerifier().capture_screenshot("<html></html>", out) == str(out)
    assert out.exists()
```

- [x] **Step 2: Run the tests to verify they fail**

Run: `PYTHONPATH=. pytest -q tests/test_browser_screenshot.py`
Expected: FAIL with `AttributeError: capture_screenshot`.

- [x] **Step 3: Implement the hook**

Follow the browser module’s existing import-deferral pattern. Raise `BrowserUnavailable` when Playwright is absent, create `out_path.parent`, call `page.set_content(html_code, wait_until="load")`, screenshot with `full_page=True`, and return `str(out_path)`.

- [x] **Step 4: Run the tests to verify they pass**

Run: `PYTHONPATH=. pytest -q tests/test_browser_screenshot.py`
Expected: PASS.

- [x] **Step 5: Checkpoint**

Record in plan: screenshot hook exists and degrades honestly; no VLM call added.

---

### Task 5: Calibration, documentation, and full proof

**Files:**
- Modify: `README.md`, `.opencode/skills/tawatur-ui/SKILL.md`, `pyproject.toml`
- Conditionally modify: `tawatur/generator.py`, `tawatur/fallback.py`
- Test: full suite

**Interfaces:**
- Consumes: all prior tasks.
- Produces: version `0.3.0`; documentation of the third gate; full-suite green proof.

- [x] **Step 1: Run the full suite and calibrate without weakening thresholds**

Run: `PYTHONPATH=. pytest -q`
Expected: all tests pass, including the pre-existing generated-template and minimal-fallback `Grade.Y` proofs. If either fails aesthetics, add a real intermediate heading/text size in `generator.py` or `fallback.py`; do not lower `C_MIN`, widen `M` bounds, or relax hierarchy.

- [x] **Step 2: Update docs and version**

Set `pyproject.toml` version to `0.3.0`. Document the third verdict, exact sterile finding, and screenshot hook in `README.md` and `.opencode/skills/tawatur-ui/SKILL.md`. State explicitly that VLM judging is external and never changes the grade from inside the package.

- [x] **Step 3: Run the exact CLI proof**

Run:

```bash
python -m tawatur verify C:/Users/Dell/AppData/Local/Temp/opencode/tawatur_deep_craft_proof.html --prompt "a calm dashboard for on-call engineers" --json
```

Expected: exit code `0`; `grade == "Y"`; `is_catastrophic == false`; `safety.passed == true`; `craft.passed == true`; `aesthetics.passed == true`; `assertions` line is `35/35` or higher.

- [x] **Step 4: Review the diff**

Inspect every changed file for accidental threshold changes, external calls, or safety/craft behaviour changes. Confirm the working tree contains no screenshots, API keys, or generated report artifacts that were not intentionally added.

- [x] **Step 5: Checkpoint**

Record command, exit code, grade, catastrophic flag, and all three verdicts. Ask before any commit or push.
